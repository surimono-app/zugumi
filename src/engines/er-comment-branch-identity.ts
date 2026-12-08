/** Preserve every non-layout attribute, source character and effective paint.
 * Only explicitly owned geometry and automatic whitespace presentation may
 * change. Reflow replaces text spans, so text paint is compared per character. */
export function erCommentBranchIdentity(
  svg: SVGSVGElement,
  mutable: Map<Element, Set<string>>,
) {
  const elements = () =>
    [svg, ...svg.querySelectorAll("*")].filter(
      (element) => element.localName === "text" || !element.closest("text"),
    );
  const originalElements = elements();
  const properties = [
    "fill",
    "stroke",
    "stroke-width",
    "stroke-dasharray",
    "stroke-linecap",
    "stroke-linejoin",
    "opacity",
    "fill-opacity",
    "stroke-opacity",
    "font-size",
    "font-family",
    "font-weight",
    "font-style",
    "text-decoration-line",
    "letter-spacing",
    "word-spacing",
    "display",
    "visibility",
    "filter",
    "clip-path",
    "mask",
    "mix-blend-mode",
    "vector-effect",
    "text-shadow",
  ];
  const attributes = (element: Element) =>
    [...element.attributes]
      .filter((attribute) => !mutable.get(element)?.has(attribute.name))
      .map((attribute) => {
        if (attribute.name !== "style")
          return [attribute.namespaceURI, attribute.name, attribute.value];
        const style = (element as SVGElement).style;
        const declarations = [...style]
          .filter((name) => !mutable.get(element)?.has(`style.${name}`))
          .map((name) => [
            name,
            style.getPropertyValue(name),
            style.getPropertyPriority(name),
          ])
          .sort();
        return declarations.length ? [null, "style", declarations] : null;
      })
      .filter((attribute) => attribute !== null)
      .sort();
  const paint = (element: Element) => {
    const style = getComputedStyle(element);
    return properties.map((property) => style.getPropertyValue(property));
  };
  const snapshot = () => {
    const current = elements();
    if (
      current.length !== originalElements.length ||
      current.some((element, index) => element !== originalElements[index])
    )
      throw Error("ER comment branch element ownership changed");
    return JSON.stringify(
      current.map((element) => {
        const characters =
          element.localName === "text"
            ? [...element.querySelectorAll("tspan")]
                .filter((span) => !span.children.length)
                .flatMap((span) => {
                  const values = attributes(span);
                  const style = paint(span);
                  return [...(span.textContent ?? "")].map((character) => [
                    character,
                    values,
                    style,
                  ]);
                })
            : undefined;
        return [
          attributes(element),
          paint(element),
          element.localName === "text" || element.localName === "style"
            ? element.textContent
            : undefined,
          characters,
        ];
      }),
    );
  };
  const original = snapshot();
  return () => original === snapshot();
}
