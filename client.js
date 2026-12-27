import { marked } from "marked";
import DOMPurify from "dompurify";
import { profiles, mediaModels } from "./models.js";
export { profiles, mediaModels };
export const markdown = (text) =>
  DOMPurify.sanitize(marked.parse(String(text), { breaks: true }), {
    ALLOWED_TAGS: [
      "p",
      "br",
      "strong",
      "em",
      "ul",
      "ol",
      "li",
      "blockquote",
      "pre",
      "code",
      "h1",
      "h2",
      "h3",
      "h4",
      "hr",
      "table",
      "thead",
      "tbody",
      "tr",
      "th",
      "td",
      "a",
      "del",
    ],
    ALLOWED_ATTR: ["href", "title", "class"],
    ALLOWED_URI_REGEXP: /^https?:\/\//i,
  });
