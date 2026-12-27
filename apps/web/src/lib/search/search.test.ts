import { describe, it, expect } from "vitest";
import { search } from "./search";
import { buildIndex, type SearchDoc } from "./build-index";
import type { CourseOffering } from "@/lib/data/types";

function doc(offeringId: string, name: string, code: string, blobExtra = ""): SearchDoc {
  const blob = (name + code + blobExtra).normalize("NFKC").toLowerCase().replace(/\s+/g, "");
  const bg = new Set<string>();
  for (let i = 0; i < blob.length - 1; i++) bg.add(blob.slice(i, i + 2));
  return { offeringId, codeKeys: [code.toLowerCase()], nameKey: name.toLowerCase(), blob, bigrams: bg };
}

const docs: SearchDoc[] = [
  doc("360712", "資料結構", "2b05003", "王老師"),
  doc("360820", "演算法", "2b05004", "李老師"),
  doc("360905", "資料庫系統", "2b05010", "陳老師"),
];

describe("search", () => {
  it("exact offering_id ranks first", () => {
    expect(search(docs, "360712")[0].offeringId).toBe("360712");
  });
  it("name substring/bigram finds courses ('資料' → 資料結構 & 資料庫系統)", () => {
    const ids = search(docs, "資料").map((d) => d.offeringId);
    expect(ids).toContain("360712");
    expect(ids).toContain("360905");
    expect(ids).not.toContain("360820");
  });
  it("teacher name is searchable (search anything)", () => {
    expect(search(docs, "李老師").map((d) => d.offeringId)).toEqual(["360820"]);
  });
  it("empty query returns all (capped)", () => {
    expect(search(docs, "  ")).toHaveLength(3);
  });
  it("respects result cap", () => {
    expect(search(docs, "", { limit: 2 })).toHaveLength(2);
  });
});

// Zhuyin fallback: docs built from real course shapes so `fields` is populated.
const courses = [
  { offering_id: "360712", course_code: "2B05003", name: { zh: "資料結構", en: "Data Structures" },
    teachers: [{ code: "1", name: "王小明" }], unit_code: "59", unit_name: "資工系", notes_raw: "限資工系",
    classes: [{ code: "2652", name: "資工二", kind: "regular" }] },
  { offering_id: "360820", course_code: "2B05004", name: { zh: "演算法", en: "Algorithms" },
    teachers: [{ code: "2", name: "林小美" }], unit_code: "59", unit_name: "資工系", notes_raw: "",
    classes: [{ code: "2653", name: "資工三", kind: "regular" }] },
  { offering_id: "361001", course_code: "3A01001", name: { zh: "銀行實務", en: "Banking Practice" },
    teachers: [{ code: "3", name: "陳大文" }], unit_code: "61", unit_name: "經管系", notes_raw: "",
    classes: [{ code: "2701", name: "經管三", kind: "regular" }] },
] as unknown as CourseOffering[];
const real = buildIndex(courses);
const ids = (q: string) => search(real, q).map((d) => d.offeringId);

describe("search — zhuyin fallback (wrong input method)", () => {
  it("finds a course by Dachen keys, with the space key as first tone", () => {
    expect(ids("y xul4ru,6e.4")).toEqual(["360712"]); // 資料結構
    expect(ids("u03nj04z83")).toEqual(["360820"]);    // 演算法
  });
  it("finds a teacher by Dachen keys", () => {
    expect(ids("xup6vul3ao3")).toEqual(["360820"]);   // 林小美
  });
  it("accepts keys typed out of order within a syllable", () => {
    expect(ids("upx6uvl3ao3")).toEqual(["360820"]);   // ㄧㄣㄌˊ ㄧㄒㄠˇ …
  });
  it("matches while the last syllable is unfinished", () => {
    expect(ids("y xul4r")).toEqual(["360712"]);
  });
  it("matches bopomofo that is still being composed", () => {
    expect(ids("ㄗ ㄌㄧㄠˋ")).toEqual(["360712"]);
    expect(ids("資料ㄐㄧㄝˊ")).toEqual(["360712"]);
  });
  it("picks the reading that fits a polyphonic character", () => {
    expect(ids("up6c;6")).toEqual(["361001"]);        // 銀行 ㄧㄣˊ ㄏㄤˊ
  });
  it("matches words that sit in different fields", () => {
    expect(ids("資工 演算")).toEqual(["360820"]);
    expect(ids("y ej/  u03nj04")).toEqual(["360820"]);
  });
  it("does not run when the text search already has results", () => {
    // "up" is a substring of nothing here, but "data" is: text results win, no phonetic extras.
    expect(ids("data")).toEqual(["360712"]);
    expect(ids("2b05")).toEqual(["360712", "360820"]);
    expect(ids("資料")).toEqual(["360712"]);
  });
  it("returns nothing for input that is neither text nor zhuyin", () => {
    expect(ids("qqqq")).toEqual([]);
    expect(ids("led")).toEqual([]);
  });
  it("does not search notes phonetically", () => {
    expect(ids("vu04y ")).toEqual([]);                 // 限資 — only in notes_raw
  });
  it("respects the result cap", () => {
    expect(search(real, "y ej/ ", { limit: 1 })).toHaveLength(1); // 資工
  });
  it("finds a course when the input method picked a wrong homophone", () => {
    expect(ids("資料節構")).toEqual(["360712"]);
    expect(ids("演蒜法")).toEqual(["360820"]);
  });
  it("ranks a course-name match ahead of a teacher or unit match", () => {
    const docs = buildIndex([
      { offering_id: "1", course_code: "A", name: { zh: "微積分", en: null }, teachers: [{ code: "1", name: "林設計" }], unit_name: "X", classes: [] },
      { offering_id: "2", course_code: "B", name: { zh: "設計思考", en: null }, teachers: [{ code: "2", name: "王大明" }], unit_name: "Y", classes: [] },
    ] as unknown as CourseOffering[]);
    expect(search(docs, "gk4ru4").map((d) => d.offeringId)).toEqual(["2", "1"]); // 設計
  });
  it("matches codes literally across fields but never reads them as zhuyin", () => {
    expect(ids("2b05003 y xul4")).toEqual(["360712"]); // 課程編碼 + 資料
    const docs = buildIndex([
      { offering_id: "機械", course_code: "X", name: { zh: "A", en: null }, teachers: [], unit_name: "", classes: [] },
    ] as unknown as CourseOffering[]);
    expect(search(docs, "ru vu,4")).toEqual([]);
  });
});
