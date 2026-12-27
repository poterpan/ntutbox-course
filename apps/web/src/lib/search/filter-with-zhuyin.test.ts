import { describe, it, expect } from "vitest";
import { filterWithZhuyin } from "./filter-with-zhuyin";

const units = [
  { code: "59", name: "資工系" },
  { code: "36", name: "電機系" },
  { code: "XJ", name: "機械系" },
  { code: "70", name: "通識中心" },
];
const names = (q: string) =>
  filterWithZhuyin(units, q, (u) => [u.name], (u) => [u.code]).map((u) => u.name);

describe("filterWithZhuyin", () => {
  it("empty query returns everything in order", () => {
    expect(names("  ")).toEqual(["資工系", "電機系", "機械系", "通識中心"]);
  });
  it("keeps the original contains-matching, in list order", () => {
    expect(names("系")).toEqual(["資工系", "電機系", "機械系"]);
    expect(names("機")).toEqual(["電機系", "機械系"]);
    expect(names("xj")).toEqual(["機械系"]);
    expect(names("59")).toEqual(["資工系"]);
  });
  it("falls back to zhuyin only when nothing contains the query", () => {
    expect(names("y ej/ ")).toEqual(["資工系"]);        // ㄗ ㄍㄨㄥ
    expect(names("2u04ru ")).toEqual(["電機系"]);       // ㄉㄧㄢˋ ㄐㄧ
    expect(names("ㄊㄨㄥ ㄕˋ")).toEqual(["通識中心"]);   // 組字中的注音
    expect(names("ru vu4")).toEqual(["電機系", "機械系"]); // 機 + 系 / 機 械（ㄒㄧㄝˋ 的開頭）
  });
  it("accepts keys typed out of order and a wrong homophone", () => {
    expect(names("y je/ ")).toEqual(["資工系"]);
    expect(names("資公")).toEqual(["資工系"]);
  });
  it("never reads codes as zhuyin", () => {
    // "xj" 是代碼的原文；"xju" 不是任何原文，注音解讀（ㄌㄨㄧ）也對不上名稱
    expect(names("xju")).toEqual([]);
    const items = [{ code: "機械", name: "A" }];
    expect(filterWithZhuyin(items, "ru vu,4", (i) => [i.name], (i) => [i.code])).toEqual([]);
    expect(filterWithZhuyin(items, "ru vu,4", (i) => [i.name, i.code])).toEqual(items);
  });
  it("returns nothing for input that is neither text nor zhuyin", () => {
    expect(names("qqqq")).toEqual([]);
  });
});
