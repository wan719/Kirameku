import assert from "node:assert/strict";
import test from "node:test";
import { sanitizeMarkdownHtml } from "../lib/markdown-html.ts";

test("preserves markdown formatting, safe links and syntax highlighting", () => {
  const html = sanitizeMarkdownHtml(
    '<h2>标题</h2><a href="https://example.test">链接</a>' +
      '<pre><code class="hljs language-ts"><span class="hljs-keyword">const</span></code></pre>' +
      '<table><tbody><tr><td>正文</td></tr></tbody></table>',
  );

  assert.match(html, /<h2>标题<\/h2>/);
  assert.match(html, /href="https:\/\/example\.test"/);
  assert.match(html, /class="hljs language-ts"/);
  assert.match(html, /class="hljs-keyword"/);
  assert.match(html, /<td>正文<\/td>/);
});

test("drops untrusted elements, attributes and URL schemes", () => {
  const html = sanitizeMarkdownHtml(
    '<script type="application/json">fixture</script><iframe title="fixture"></iframe>' +
      '<img src="/images/test.webp" onload="fixture" style="color:red" alt="示例">' +
      '<a href="file:///fixture">本地路径</a>',
  );

  assert.doesNotMatch(html, /script|iframe|fixture|onload|style|file:/);
  assert.match(html, /src="\/images\/test\.webp"/);
  assert.match(html, /<a>本地路径<\/a>/);
});
