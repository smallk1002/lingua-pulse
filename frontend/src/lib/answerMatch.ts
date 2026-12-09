// ============================================================
// 打字判定工具
// 忽略大小写、全半角、重音符号与所有标点/符号差异
// （— 破折号、“引号”、’撇号、连字符等都不需要用户输入）
// ============================================================

export function normalizeForMatch(text: string): string {
  return text
    .normalize("NFKD")
    .toLowerCase()
    .replace(/[\p{M}\p{P}\p{S}\u02BC]/gu, "");
}

/** 单词是否匹配：输入与目标在忽略标点/大小写/重音后一致 */
export function isWordMatch(input: string, target: string): boolean {
  return normalizeForMatch(input) === normalizeForMatch(target);
}
