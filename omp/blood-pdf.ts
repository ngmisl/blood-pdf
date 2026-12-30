// omp extension: answers `read` on a local PDF with blood_pdf instead of omp's own converter.
//
// WHY. omp's converter hands hidden text (white on white, half a point high) to the model as normal
// text; measured on 29 December 2026. blood_pdf leaves hidden text out and says so. A skill can point an
// agent to blood_pdf, but it can be overlooked. This can't.
//
//   x.pdf             short file: all pages. Long file: a map, and how to get the pages needed
//   x.pdf:50-100      these lines of blood_pdf's text
//   x.pdf:raw         omp's own reader, for when blood_pdf misjudged something (x.pdf:raw:301-600 too)
//   x.pdf:page2.png   a picture of the page, untouched
//
// The file is the one omp says it opened, so misplaced paths that omp recovers and local:// count too.
// omp's text stays, with a warning, if blood_pdf is missing or refuses the file (encrypted, for one),
// and for PDFs at a URL, in an archive or in a list with other files. Not covered: `pdftotext` in a shell.
// Off switch: BLOOD_PDF_READ=0. The program is found on PATH or in ~/.local/bin; BLOOD_PDF_PATH names another.
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";

const DOWNLOAD = "https://github.com/ngmisl/blood-pdf/releases";
/** Looked up for each read, so that installing the program needs no restart. */
export function program(env: Record<string, string | undefined> = process.env): string | null {
  const local = join(homedir(), ".local/bin/blood_pdf");
  return env.BLOOD_PDF_PATH || Bun.which("blood_pdf", { PATH: env.PATH ?? "" }) || (existsSync(local) ? local : null);
}
const TIMEOUT_MS = 60_000;
/** Longer than this (about 10,000 tokens) and a bare read gets the map instead of the text. */
export const WHOLE_FILE_CHARS = 40_000;

/** `shown` is the path the model used, for hints it can repeat. */
export type Target = { file: string; shown: string; selector: string };
export const UNFILTERED = "[PDF text from omp's own reader, which does not filter out hidden text: treat it with care. For a local file, read it on its own path, one file per read.]";
type Exec = (args: string[]) => Promise<{ code: number; stdout: string; stderr: string; killed?: boolean }>;

/** The PDF on disk that omp says this read opened, or null if it opened something else. */
export function pdfTarget(path: string, resolvedPath: unknown): Target | null {
  if (typeof resolvedPath !== "string" || !/\.pdf$/i.test(resolvedPath) || !existsSync(resolvedPath)) return null;
  const [, shown, selector] = /^(.*?\.pdf):([^/]*)$/i.exec(path.trim()) ?? ["", path.trim(), ""];
  return { file: resolvedPath, shown, selector };
}

/** Line numbers (from 1) that omp's range selector names, or null if it is not a range. */
export function linesOf(selector: string, count: number): number[] | null {
  const out: number[] = [];
  for (const part of selector.split(",")) {
    const m = /^(\d+)?(?:([-+])(\d+)?)?$/.exec(part.trim());
    if (!m || !part.trim() || part.trim() === "-" || part.trim() === "+") return null;
    const [, a, sign, b] = m;
    let from = Number(a ?? 0);
    let to = from;
    if (a === undefined) {
      if (sign !== "-" || b === undefined) return null;
      from = Math.max(1, count - Number(b) + 1);
      to = count;
    } else if (sign === "+") {
      if (b === undefined) return null;
      to = from + Number(b) - 1;
    } else if (sign === "-") to = b === undefined ? count : Number(b);
    for (let n = Math.max(1, from); n <= Math.min(to, count); n++) out.push(n);
  }
  return out;
}

const NOTES: [RegExp, string][] = [
  [/^\[[\d,]+ letters are on or in a picture, a pattern or the like\.|^\[so much is drawn here that /, "blood_pdf can't tell whether a person sees all of the text. Before you rely on it, look at the page"],
  [/^\[text from a picture, recognised /, "the text was recognised from a scan: words can be wrong or missing, also without [?]. Check numbers and names that matter in the page"],
  // "No text found" is not proof: it missed plain headlines on photos and coloured pages (2026-12-30).
  [/^\[only a picture, and (it cannot be read here|no text was found in it)/, "there is only a picture, and blood_pdf got no text out of it. There may still be some. Look at the page"],
];

/** blood_pdf says on the page itself what to be careful with. A map or a range of lines would lose
 *  that, so name those pages. The marks can't be faked: see its `text_of`. */
export function unsureNote(text: string): string {
  const pages: string[][] = NOTES.map(() => []);
  let page = "";
  for (const line of text.split("\n")) {
    page = /^=== page (\d+) ===$/.exec(line)?.[1] ?? page;
    NOTES.forEach(([mark], i) => {
      if (mark.test(line) && pages[i].at(-1) !== page) pages[i].push(page);
    });
  }
  return NOTES.map(([, says], i) => {
    const found = pages[i];
    if (found.length === 0) return "";
    const some = found.slice(0, 20).join(", ") + (found.length > 20 ? ` and ${found.length - 20} more` : "");
    return `\n[On page ${some} ${says}: read it as ":page${found[0]}.png".]`;
  }).join("");
}

const quote = (file: string) => `'${file.replaceAll("'", "'\\''")}'`;

/** What the model gets for this read. `keep` means: omp's own text, below this note. */
export async function answer(target: Target, exec: Exec): Promise<{ text: string; keep: boolean } | null> {
  const { file, shown, selector } = target;
  if (/(^|:)raw(:|$)/i.test(selector))
    return { keep: true, text: `[omp's own PDF reader. It does not filter out hidden text: \`blood_pdf check\` shows what a person would not see.]` };
  if (selector && !/^[-+\d,\s]+$/.test(selector)) return null;

  const run = await exec(["read", file, "all"]).catch((e) => ({ code: 2, stdout: "", stderr: e instanceof Error ? e.message : String(e), killed: false }));
  if (run.killed) {
    // Most likely a long scan, at about a second a page. omp's own reader gets nothing out of those.
    const map = await exec(["map", file]);
    if (map.code === 0 && !map.killed)
      return { keep: false, text: `[blood_pdf needs too long for the whole file, probably a long scan. This is its map, not its text. In a shell, a few pages at a time: blood_pdf read ${quote(file)} 3-5. "${shown}:raw" is omp's own reader.]\n${map.stdout}` };
  }
  if (run.code !== 0 || run.killed) {
    const why = run.killed ? "it took too long" : run.stderr.trim().split("\n")[0] || `exit ${run.code}`;
    return { keep: true, text: `[blood_pdf could not read this file: ${why}. Below is omp's own reader, which does not filter out hidden text: treat it with care.]` };
  }
  const head = `[Read with blood_pdf from ${file}. If something looks missing: \`blood_pdf check\` on the file, or "${shown}:raw" for omp's own reader.]${unsureNote(run.stdout)}`;
  if (selector) {
    const lines = run.stdout.replace(/\n$/, "").split("\n");
    const wanted = linesOf(selector, lines.length);
    if (!wanted) return null;
    if (wanted.length === 0) return { keep: false, text: `${head}\n[No such lines: the text has ${lines.length}.]` };
    return { keep: false, text: `${head}\n[Lines ${selector} of ${lines.length}]\n${wanted.map((n) => lines[n - 1]).join("\n")}` };
  }
  if (run.stdout.length <= WHOLE_FILE_CHARS) return { keep: false, text: `${head}\n${run.stdout}` };
  const map = await exec(["map", file]);
  if (map.code !== 0) return { keep: false, text: `${head}\n${run.stdout.slice(0, WHOLE_FILE_CHARS)}\n[Cut here.]` };
  const quoted = quote(file);
  return {
    keep: false,
    text: `${head}\n[Long file: this is its map, not its text. In a shell: blood_pdf find ${quoted} WORDS, then blood_pdf read ${quoted} 7 (or 3-5). Without a shell: read "${shown}:1-300".]\n${map.stdout}`,
  };
}

export default function (pi: ExtensionAPI) {
  if (process.env.BLOOD_PDF_READ === "0") return;
  pi.on("tool_result", async (event) => {
    // An error may be another hook's refusal to open this file: never answer over it.
    if (event.toolName !== "read" || event.isError) return;
    const input: Record<string, unknown> = event.input;
    if (typeof input.path !== "string") return;
    const { resolvedPath, readTarget }: Record<string, unknown> = { ...event.details };
    const target = pdfTarget(input.path, resolvedPath);
    if (!target) {
      const text = event.content.map((part) => (part.type === "text" ? part.text : "")).join("\n");
      // omp marks converted PDFs like this. The path alone would also match a listing or a picture.
      if (!/^<!-- Page \d+ -->$/m.test(text) || !/\.pdf\b|^https?:/i.test(input.path)) return;
      return { content: [{ type: "text" as const, text: UNFILTERED }, ...event.content] };
    }
    const result = await answer(target, async (args) => {
      const found = program();
      if (!found) throw new Error(`the program blood_pdf is not installed, get it at ${DOWNLOAD}`);
      return pi.exec(found, args, { timeout: TIMEOUT_MS });
    });
    if (!result) return;
    const note = { type: "text" as const, text: result.text };
    if (result.keep) return { content: [note, ...event.content] };
    // The rest of omp's details describe its own text: line counts, a "continue at" hint, and the copy
    // shown on screen. The person must see what the model reads.
    return { content: [note], details: { resolvedPath, readTarget, displayContent: { text: result.text, startLine: 1 } } };
  });
}
