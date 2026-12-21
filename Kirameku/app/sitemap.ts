import type { MetadataRoute } from "next";
import { siteConfig } from "@/siteConfig";

export const dynamic = "force-dynamic";

const API = process.env.KIRAMEKU_API_ORIGIN || "http://127.0.0.1:8000";

interface PostSummary {
  slug: string;
  updated_at?: string;
  created_at?: string;
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const baseUrl = siteConfig.url.replace(/\/+$/, "");
  const now = new Date();

  const staticRoutes = [
    "",
    "/posts",
    "/projects",
    "/moments",
    "/photowall",
    "/friends",
    "/about",
    "/messages",
    "/timeline",
    "/music",
    "/bookmark",
    "/garden",
  ];

  const entries: MetadataRoute.Sitemap = staticRoutes.map((route) => ({
    url: `${baseUrl}${route || "/"}`,
    lastModified: now,
    changeFrequency: route === "" || route === "/posts" ? "daily" : "weekly",
    priority: route === "" ? 1.0 : route === "/posts" ? 0.9 : 0.7,
  }));

  try {
    const res = await fetch(`${API}/api/posts?page=1&page_size=200`, {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    if (res.ok) {
      const data = await res.json();
      const posts: PostSummary[] = Array.isArray(data) ? data : data?.items ?? [];
      for (const post of posts) {
        if (!post?.slug) continue;
        const lastMod = post.updated_at || post.created_at;
        entries.push({
          url: `${baseUrl}/posts/${encodeURIComponent(post.slug)}`,
          lastModified: lastMod ? new Date(lastMod) : now,
          changeFrequency: "monthly",
          priority: 0.8,
        });
      }
    }
  } catch {
    // Gracefully return static routes if backend is temporarily unreachable
  }

  return entries;
}
