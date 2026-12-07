import { normalizeSvg } from "../src/engines/svg";

function inspect(svg: SVGSVGElement) {
  return {
    language: svg.getAttribute("lang"),
    xmlLanguage: svg.getAttributeNS(
      "http://www.w3.org/XML/1998/namespace",
      "lang",
    ),
    texts: [...svg.querySelectorAll<SVGTextElement>("text")].map((text) => {
      const box = text.getBBox();
      return {
        text: text.textContent,
        width: box.width,
        height: box.height,
        x: box.x,
        y: box.y,
        language: text.getAttribute("lang"),
        xmlLanguage: text.getAttributeNS(
          "http://www.w3.org/XML/1998/namespace",
          "lang",
        ),
        font: getComputedStyle(text).fontFamily,
      };
    }),
  };
}

Object.assign(globalThis, {
  ZugumiLanguageProbe: {
    inspect,
    normalize(source: string) {
      let live: ReturnType<typeof inspect> | undefined;
      const result = normalizeSvg(source, {
        observe: (svg) => {
          live = inspect(svg);
        },
      });
      return { ...result, live };
    },
  },
});
