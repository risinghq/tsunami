/**
 * Reads numeric matrices from a MATLAB level 5 MAT-file, the format of the
 * model's own data files. The format nests tagged elements: a tag holds a type
 * and a byte count, and the data that follows is padded to 8 bytes.
 * https://www.mathworks.com/help/pdf_doc/matlab/matfile_format.pdf
 */

/** Values in column order, as MATLAB stores them. */
export interface Matrix {
  rows: number;
  columns: number;
  values: ArrayLike<number>;
}

const HEADER_BYTES = 128;
const TYPE_INT16 = 3;
const TYPE_DOUBLE = 9;
const TYPE_MATRIX = 14;
const TYPE_COMPRESSED = 15;

interface Element {
  type: number;
  data: Uint8Array<ArrayBuffer>;
  /** Offset of the element that follows. */
  end: number;
}

function elementAt(bytes: Uint8Array<ArrayBuffer>, offset: number): Element {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const word = view.getUint32(offset, true);
  // Data of up to 4 bytes shares the tag's 8 bytes, with its size in the upper half.
  if (word > 0xffff) {
    const data = bytes.subarray(offset + 4, offset + 4 + (word >>> 16));
    return { type: word & 0xffff, data, end: offset + 8 };
  }
  const size = view.getUint32(offset + 4, true);
  const start = offset + 8;
  // A compressed element is the one kind without padding.
  const padded = word === TYPE_COMPRESSED ? size : Math.ceil(size / 8) * 8;
  return { type: word, data: bytes.subarray(start, start + size), end: start + padded };
}

async function inflate(data: Uint8Array<ArrayBuffer>): Promise<Uint8Array<ArrayBuffer>> {
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function numbers({ type, data }: Element): ArrayLike<number> {
  // A typed array needs an aligned start, which a copy has.
  const { buffer } = data.slice();
  if (type === TYPE_INT16) return new Int16Array(buffer);
  if (type === TYPE_DOUBLE) return new Float64Array(buffer);
  throw new Error(`MAT-file values of type ${type} are not supported`);
}

/** A matrix holds its flags, its dimensions, its name and its values, in that order. */
function matrixOf(data: Uint8Array<ArrayBuffer>): [string, Matrix] {
  const flags = elementAt(data, 0);
  const dimensions = elementAt(data, flags.end);
  const name = elementAt(data, dimensions.end);
  const [rows, columns] = new Int32Array(dimensions.data.slice().buffer);
  return [
    new TextDecoder().decode(name.data),
    { rows, columns, values: numbers(elementAt(data, name.end)) },
  ];
}

/** The file's matrices by name. */
export async function readMatFile(file: ArrayBuffer): Promise<Map<string, Matrix>> {
  const bytes = new Uint8Array(file);
  const elements: Element[] = [];
  for (let offset = HEADER_BYTES; offset < bytes.length; offset = elements.at(-1)!.end) {
    elements.push(elementAt(bytes, offset));
  }
  const matrices = await Promise.all(
    elements.map(async ({ type, data }) => {
      if (type === TYPE_MATRIX) return matrixOf(data);
      if (type === TYPE_COMPRESSED) return matrixOf(elementAt(await inflate(data), 0).data);
      throw new Error(`MAT-file element of type ${type} is not supported`);
    }),
  );
  return new Map(matrices);
}
