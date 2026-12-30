// Run: bun test ./omp/test/blood-pdf.test.ts   (the leading ./ matters)
// In its own folder because omp loads every file in an extensions folder as an extension.
import { afterAll, describe, expect, test } from "bun:test";
import { chmodSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import extension, { answer, linesOf, pdfTarget, program, UNFILTERED, unsureNote, WHOLE_FILE_CHARS } from "../blood-pdf";

const dir = mkdtempSync(join(tmpdir(), "blood-pdf-"));
afterAll(() => rmSync(dir, { recursive: true }));
for (const name of ["a.pdf", "B C.PDF", "x.pdf.old.pdf", "note.txt"]) writeFileSync(join(dir, name), "");

const says = (stdout: string, code = 0, stderr = "") => async (args: string[]) =>
  args[0] === "map" ? { code: 0, stdout: "THE MAP\n", stderr: "" } : { code, stdout, stderr };

describe("which reads are ours", () => {
  const cases: [string, string, string | null, string?][] = [
    // what the model asked for, the file omp says it opened, our name for it, selector
    ["a.pdf", "a.pdf", "a.pdf", ""],
    ["a.pdf:5-9", "a.pdf", "a.pdf", "5-9"],
    ["B C.PDF:raw", "B C.PDF", "B C.PDF", "raw"],
    ["x.pdf.old.pdf", "x.pdf.old.pdf", "x.pdf.old.pdf", ""],
    ["x.pdf.old.pdf:7", "x.pdf.old.pdf", "x.pdf.old.pdf", "7"],
    ["a.pdf:raw:301-600", "a.pdf", "a.pdf", "raw:301-600"],
    ["a.pdf:2-4:raw", "a.pdf", "a.pdf", "2-4:raw"],
    ["a.pdf:page2.png", "a.pdf", "a.pdf", "page2.png"],
    ["local://a.pdf:3", "a.pdf", "local://a.pdf", "3"],
    ["wrong/place/a.pdf", "a.pdf", "wrong/place/a.pdf", ""],
    ["note.txt", "note.txt", null],
    ["pack.zip:a.pdf", "pack.zip:a.pdf", null],
  ];
  for (const [path, opened, shown, selector] of cases)
    test(path, () => {
      const file = join(dir, opened);
      expect(pdfTarget(path, file)).toEqual(shown === null ? null : { file, shown, selector: selector ?? "" });
    });
  test("a URL: omp names no file", () => expect(pdfTarget("https://example.com/a.pdf", undefined)).toBeNull());
});

test("the program: a named one first, then the one on PATH", () => {
  const onPath = join(dir, "blood_pdf");
  writeFileSync(onPath, "#!/bin/sh\n");
  chmodSync(onPath, 0o755);
  expect(program({ PATH: dir })).toBe(onPath);
  expect(program({ PATH: dir, BLOOD_PDF_PATH: "/else/where" })).toBe("/else/where");
});

test("line ranges mean what they mean in omp", () => {
  expect(linesOf("2-4", 9)).toEqual([2, 3, 4]);
  expect(linesOf("8-", 9)).toEqual([8, 9]);
  expect(linesOf("2+3", 9)).toEqual([2, 3, 4]);
  expect(linesOf("-2", 9)).toEqual([8, 9]);
  expect(linesOf("1,3-4", 9)).toEqual([1, 3, 4]);
  expect(linesOf("50-60", 9)).toEqual([]);
  for (const bad of ["", "-", "x", "1-2-3", "2+"]) expect(linesOf(bad, 9)).toBeNull();
});

describe("what the model gets", () => {
  const a = { file: join(dir, "a.pdf"), shown: "a.pdf", selector: "" };
  test("short file: its text, not omp's", async () => {
    const r = await answer(a, says("PAGE TEXT\n"));
    expect(r?.keep).toBe(false);
    expect(r?.text).toContain("PAGE TEXT");
  });
  test("long file: the map, and a shell command that survives a quote in the name", async () => {
    const r = await answer({ file: "/x/it's.pdf", shown: "it's.pdf", selector: "" }, says("w".repeat(WHOLE_FILE_CHARS + 1)));
    expect(r?.text).toContain("THE MAP");
    expect(r?.text).toContain(`'/x/it'\\''s.pdf'`);
    expect(r!.text.length).toBeLessThan(1000);
  });
  test("a range of lines", async () => {
    const r = await answer({ ...a, selector: "2" }, says("one\ntwo\nthree\n"));
    expect(r?.text).toContain("two");
    expect(r?.text).not.toContain("three");
  });
  test("a page blood_pdf can't judge is named, also when only a range or the map is shown", async () => {
    const note = "[1,204 letters are on or in a picture, a pattern or the like. Whether a person sees them is not known]";
    const text = `=== page 1 ===\nfine\n=== page 2 ===\nodd\n${note}\n`;
    for (const selector of ["", "2"]) expect((await answer({ ...a, selector }, says(text)))?.text).toContain("On page 2 blood_pdf");
    expect((await answer(a, says(text + "w".repeat(WHOLE_FILE_CHARS))))?.text).toContain("On page 2 blood_pdf");
    expect(unsureNote("=== page 3 ===\n[so much is drawn here that not all of it was followed. x]\n")).toContain("On page 3 ");
    expect(unsureNote("=== page 1 ===\nfine\n")).toBe("");
  });
  test("scans: recognised pages and unreadable pictures are named", () => {
    const note = unsureNote(
      "=== page 1 ===\n[text from a picture, recognised by this program: words marked [?] are doubtful, others can be wrong as well]\nx\n=== page 4 ===\n[only a picture, and it cannot be read here: a picture packed with JPEG 2000. Look at the page itself]\n=== page 6 ===\n[only a picture, and no text was found in it]\n",
    );
    expect(note).toContain("On page 1 the text was recognised from a scan");
    expect(note).toContain("On page 4, 6 there is only a picture, and blood_pdf got no text out of it.");
    expect(note).toContain('read it as ":page4.png"');
  });
  test("a scan too long for the time limit: its map, not omp's empty text", async () => {
    const slow = async (args: string[]) => (args[0] === "map" ? { code: 0, stdout: "THE MAP\n", stderr: "" } : { code: 0, stdout: "", stderr: "", killed: true });
    const r = await answer(a, slow);
    expect(r?.keep).toBe(false);
    expect(r?.text).toContain("THE MAP");
    const stuck = await answer(a, async () => ({ code: 0, stdout: "", stderr: "", killed: true }));
    expect(stuck).toEqual({ keep: true, text: expect.stringContaining("took too long") });
  });
  test("refused, or program missing: omp's text stays, with a warning", async () => {
    const refused = await answer(a, says("", 2, "encrypted PDF\nmore"));
    expect(refused).toEqual({ keep: true, text: expect.stringContaining("encrypted PDF.") });
    const missing = await answer(a, async () => { throw new Error("ENOENT"); });
    expect(missing).toEqual({ keep: true, text: expect.stringContaining("ENOENT") });
  });
  test("page pictures are left alone, :raw keeps omp's text", async () => {
    expect(await answer({ ...a, selector: "page2.png" }, says("x"))).toBeNull();
    for (const selector of ["raw", "raw:301-600", "2-4:raw"]) expect((await answer({ ...a, selector }, says("x")))?.keep).toBe(true);
  });
});

test("never answers over an error: another hook may have refused the file", async () => {
  let handler: Function = () => {};
  let ran = 0;
  process.env.BLOOD_PDF_PATH = "/named/blood_pdf";
  extension({ on: (_: string, f: Function) => { handler = f; }, exec: async () => { ran++; return { code: 0, stdout: "SECRET", stderr: "" }; } } as never);
  const opened = join(dir, "a.pdf");
  const details = { resolvedPath: opened, totalLines: 9, displayContent: { text: "omp's text", startLine: 1 } };
  const event = { toolName: "read", input: { path: "a.pdf" }, details, content: [{ type: "text", text: "refused" }] };
  expect(await handler({ ...event, isError: true })).toBeUndefined();
  expect(ran).toBe(0);
  const answered = await handler({ ...event, isError: false });
  expect(answered.content[0].text).toContain("SECRET");
  expect(answered.details).toEqual({ resolvedPath: opened, displayContent: { text: answered.content[0].text, startLine: 1 } });
  expect(await handler({ ...event, toolName: "bash", isError: false })).toBeUndefined();

  // Converted by omp itself: a warning on top, its text below. Anything else stays as it is.
  const converted = [{ type: "text", text: "<!-- Page 1 -->\n\nhidden" }];
  for (const path of ["pack.zip:a.pdf", "a.pdf;note.txt", "https://example.com/paper"])
    expect((await handler({ toolName: "read", isError: false, input: { path }, details: {}, content: converted })).content).toEqual([{ type: "text", text: UNFILTERED }, ...converted]);
  expect(await handler({ toolName: "read", isError: false, input: { path: "notes.md" }, details: {}, content: converted })).toBeUndefined();
  expect(await handler({ toolName: "read", isError: false, input: { path: "list.pdf.txt" }, details: {}, content: [{ type: "text", text: "a.pdf" }] })).toBeUndefined();
});
