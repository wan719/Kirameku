import { connection, NextResponse } from "next/server";
import { siteConfig } from "@/siteConfig";
import { marked } from "marked";
import { sanitizeMarkdownHtml } from "@/lib/markdown-html";
import type { PostItem } from "@/app/api/posts";

const BACKEND_URL = process.env.KIRAMEKU_API_ORIGIN || "http://127.0.0.1:8000";
const fetchOptions = { next: { revalidate: 3600 } };

const FEED_AUTHOR = `guh982719@gmail.com (${siteConfig.authorName})`;

interface PostDetail extends PostItem {
  content: string;
}

export async function GET() {
  await connection();
  try {
    const listRes = await fetch(
      `${BACKEND_URL}/api/posts?status=published&size=10`,
      fetchOptions
    );
    if (!listRes.ok) throw new Error(`Backend returned ${listRes.status}`);
    const posts: PostItem[] = await listRes.json();

    // 并行拉取每篇文章的全文（markdown content）
    const detailResults = await Promise.allSettled(
      posts.map((p) =>
        fetch(`${BACKEND_URL}/api/posts/${encodeURIComponent(p.slug)}`, fetchOptions).then(
          (r) => r.json() as Promise<PostDetail>
        )
      )
    );

    const items = (
      await Promise.all(
        posts.map(async (post, i) => {
          const detail =
            detailResults[i].status === "fulfilled"
              ? detailResults[i].value
              : null;

          return generateItem(post, detail);
        })
      )
    ).join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>${escapeXml(siteConfig.title)}</title>
    <link>${escapeXml(siteConfig.url)}</link>
    <description>${escapeXml(siteConfig.bio)}</description>
    <language>zh-CN</language>
    <lastBuildDate>${new Date().toUTCString()}</lastBuildDate>
    <atom:link href="${escapeXml(`${siteConfig.url}/feed`)}" rel="self" type="application/rss+xml"/>
    <generator>Next.js</generator>
${items}
  </channel>
</rss>`;

    return new NextResponse(xml, {
      headers: {
        "Content-Type": "application/rss+xml; charset=utf-8",
      },
    });
  } catch (error) {
    console.error("RSS generation failed:", error);
    return new NextResponse("Failed to generate RSS feed", { status: 500 });
  }
}

async function generateItem(
  post: PostItem,
  detail: PostDetail | null
): Promise<string> {
  const postUrl = escapeXml(`${siteConfig.url}/posts/${encodeURIComponent(post.slug)}`);
  const pubDate = post.published_at
    ? new Date(post.published_at).toUTCString()
    : new Date(post.created_at).toUTCString();

  const categories = post.tags
    .map((tag) => `      <category>${escapeXml(tag)}</category>`)
    .join("\n");

  // 全文 HTML（markdown → HTML）
  let contentHtml = "";
  if (detail?.content) {
    try {
      contentHtml = sanitizeMarkdownHtml(await marked.parse(detail.content));
    } catch {
      contentHtml = escapeXml(detail.content);
    }
  }

  return `    <item>
      <title>${escapeXml(post.title)}</title>
      <link>${postUrl}</link>
      <guid isPermaLink="true">${postUrl}</guid>
      <description>${escapeXml(post.description || "")}</description>
      <content:encoded>${escapeXml(contentHtml)}</content:encoded>
      <pubDate>${pubDate}</pubDate>
      <author>${escapeXml(FEED_AUTHOR)}</author>${categories ? `\n${categories}` : ""}
    </item>`;
}

function escapeXml(str: string): string {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}
