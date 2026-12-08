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
    "text-decoration-color",
    "text-decoration-style",
    "text-decoration-thickness",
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
  const characterPaint = (span: Element, text: Element) => {
    const rows: string[][] = [];
    let opacity = 1;
    for (
      let ancestor: Element | null = span;
      ancestor;
      ancestor = ancestor.parentElement
    ) {
      const style = getComputedStyle(ancestor);
      const alpha = Number(style.opacity);
      if (!Number.isFinite(alpha))
        throw Error("ER text ancestor opacity is unmeasured");
      opacity *= alpha;
      // Rows are recreated during wrapping and are not stable elements in the
      // outer snapshot. Their non-inherited opacity/display and propagated
      // decoration still determine each character's painted appearance.
      if (ancestor !== span && ancestor !== text && text.contains(ancestor))
        rows.push(
          properties.map((property) => style.getPropertyValue(property)),
        );
      if (ancestor === svg) return [paint(span), rows, opacity];
    }
    throw Error("ER text escaped its SVG ancestry");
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
                  const style = characterPaint(span, element);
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
