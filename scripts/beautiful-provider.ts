import {
  parseMermaid,
  renderMermaidSVG,
  renderMermaidSVGAsync,
} from "beautiful-mermaid";

Object.assign(globalThis, {
  ZugumiBeautiful: { parseMermaid, renderMermaidSVG, renderMermaidSVGAsync },
});
