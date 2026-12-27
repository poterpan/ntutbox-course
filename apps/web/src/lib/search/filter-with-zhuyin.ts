import { search as zhuyinSearch } from "bopomatch";

/**
 * 小清單（下拉選單、教室目錄…）的過濾，維持清單原本的順序。
 *
 * 先照原本的規則比對：任一段文字或代碼「包含」查詢（忽略大小寫）。
 * 一筆都沒有時，才改用注音解讀——使用者可能忘了切輸入法（「資工」打成 `y ej/ `）、
 * 注音還在組字、或輸入法選到同音的錯字。代碼只做原文比對，不會被當成注音。
 *
 * 傳入輸入框的原始內容，不要先去掉空白：空白鍵是注音的一聲。
 */
export function filterWithZhuyin<T>(
  items: readonly T[],
  rawQuery: string,
  textOf: (item: T) => string[],
  codesOf?: (item: T) => string[],
): T[] {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return items.slice();
  const literal = items.filter((item) =>
    [...textOf(item), ...(codesOf?.(item) ?? [])].some((s) => s.toLowerCase().includes(q)),
  );
  if (literal.length > 0) return literal;
  const hits = zhuyinSearch(items, rawQuery, {
    keys: codesOf ? [textOf, { key: codesOf, phonetic: false }] : [textOf],
  });
  const matched = new Set(hits.map((hit) => hit.index));
  return items.filter((_, index) => matched.has(index));
}
