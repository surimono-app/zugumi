import { validFontName } from "./theme/validation";

/** Registers bytes supplied by the host in the document used for measurement
 * and drawing. Keep the registration until the final SVG/PDF has been printed.
 * Font data is never fetched, persisted, or embedded in renderDiagram's SVG. */
export async function registerDiagramFont(
  input: { family: string; data: ArrayBuffer | Uint8Array<ArrayBuffer> },
  doc: Document = document,
): Promise<{ family: string; dispose(): void }> {
  if (typeof input?.family !== "string" || !validFontName(input.family))
    throw new TypeError(
      "書体名には英数字、日本語、空白、ピリオド、ハイフン、下線を使えます。",
    );
  const { family, data } = input;
  if (
    !data ||
    !Number.isSafeInteger(data.byteLength) ||
    !data.byteLength ||
    (!ArrayBuffer.isView(data) &&
      Object.prototype.toString.call(data) !== "[object ArrayBuffer]")
  )
    throw new TypeError(
      "使用するフォントファイルのバイト列を指定してください。",
    );
  const Face = doc.defaultView?.FontFace ?? globalThis.FontFace;
  if (typeof Face !== "function" || !doc.fonts)
    throw new Error(
      "このブラウザーはファイルからの書体登録に対応していません。",
    );
  const face = await new Face(family, data).load();
  doc.fonts.add(face);
  return {
    family,
    dispose() {
      doc.fonts.delete(face);
    },
  };
}
