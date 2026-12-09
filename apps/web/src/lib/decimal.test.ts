import { describe, expect, it } from "vitest";

import { parseDecimal } from "./decimal";

describe("parseDecimal", () => {
  it.each([
    ["point", "7.5", {}, 7.5],
    ["comma", "7,5", {}, 7.5],
    ["spaces", " 8 , 1 ", {}, 8.1],
    ["integer", "10", {}, 10],
    ["negative", "-12.05", {}, -12.05],
    ["leading point", ".5", {}, 0.5],
    ["south", "12.05 S", { hemisphere: true }, -12.05],
    ["west in Spanish", "77,04 O", { hemisphere: true }, -77.04],
    ["west with degree sign", "77.04°W", { hemisphere: true }, -77.04],
    ["north", "3n", { hemisphere: true }, 3],
    ["east", "140 E", { hemisphere: true }, 140],
  ])("reads %s", (_name, text, options, expected) => {
    expect(parseDecimal(text, options)).toBe(expected);
  });

  it("treats an empty field as missing", () => {
    expect(parseDecimal("   ")).toBeUndefined();
  });

  it.each([
    ["letters", "siete", {}],
    ["two separators", "7.5.1", {}],
    ["hemisphere without the option", "12 S", {}],
    ["sign and hemisphere", "-12 S", { hemisphere: true }],
    ["bare hemisphere", "S", { hemisphere: true }],
  ])("rejects %s", (_name, text, options) => {
    expect(parseDecimal(text, options)).toBeNaN();
  });
});
