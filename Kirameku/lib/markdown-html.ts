import rehypeParse from "rehype-parse";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import rehypeStringify from "rehype-stringify";
import { unified } from "unified";

const markdownHtml = unified()
  .use(rehypeParse, { fragment: true })
  .use(rehypeSanitize, {
    ...defaultSchema,
    attributes: {
      ...defaultSchema.attributes,
      code: [["className", /^language-/, "hljs"]],
      span: [["className", /^hljs-/]],
    },
    protocols: {
      ...defaultSchema.protocols,
      href: ["http", "https", "mailto"],
      src: ["http", "https"],
    },
  })
  .use(rehypeStringify);

export function sanitizeMarkdownHtml(html: string): string {
  return String(markdownHtml.processSync(html));
}
