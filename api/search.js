function decodeHtml(value) {
  return String(value || "")
    .replace(/&amp;/g, "&").replace(/&quot;/g, '"')
    .replace(/&#39;|&#x27;/g, "'").replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">").replace(/&nbsp;/g, " ")
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)));
}
function stripTags(value) {
  return decodeHtml(String(value || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim());
}
function cleanUrl(raw) {
  let value = decodeHtml(raw).replace(/^\/\//, "https://");
  try {
    const parsed = new URL(value, "https://duckduckgo.com");
    const redirected = parsed.searchParams.get("uddg");
    if (redirected) value = redirected;
  } catch {}
  return value;
}
export default async function handler(req, res) {
  res.setHeader("Cache-Control", "s-maxage=60, stale-while-revalidate=300");
  if (req.method !== "GET") {
    res.setHeader("Allow", "GET");
    return res.status(405).json({ error: "Method not allowed" });
  }
  const q = String(req.query.q || "").trim().slice(0, 200);
  if (!q) return res.status(200).json({ query: "", results: [] });
  try {
    const upstream = await fetch("https://html.duckduckgo.com/html/?q=" + encodeURIComponent(q), {
      headers: { "User-Agent": "Mozilla/5.0 (compatible; DipendraSearch/1.0)" },
      signal: AbortSignal.timeout(10000)
    });
    if (!upstream.ok) throw new Error("Search provider returned " + upstream.status);
    const html = await upstream.text();
    const results = [];
    const anchorPattern = /<a\b(?=[^>]*class=["'][^"']*result__a[^"']*["'])(?=[^>]*href=["']([^"']+)["'])[^>]*>([\s\S]*?)<\/a>/gi;
    let match;
    while ((match = anchorPattern.exec(html)) && results.length < 10) {
      const url = cleanUrl(match[1]);
      if (!/^https?:\/\//i.test(url) || /duckduckgo\.com\/l\//i.test(url)) continue;
      const title = stripTags(match[2]);
      const tail = html.slice(anchorPattern.lastIndex, anchorPattern.lastIndex + 1800);
      const snippetMatch = tail.match(/class=["'][^"']*result__snippet[^"']*["'][^>]*>([\s\S]*?)<\/(?:a|div|span)>/i);
      const snippet = snippetMatch ? stripTags(snippetMatch[1]) : "Public web search result";
      if (title) results.push({ title, url, snippet });
    }
    return res.status(200).json({ query: q, results, source: "DuckDuckGo" });
  } catch (error) {
    console.error("Search request failed:", error);
    return res.status(502).json({ error: "The search provider did not respond. Please try again." });
  }
}