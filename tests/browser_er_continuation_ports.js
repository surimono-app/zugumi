/** Independent observation of painted path endpoints and their source owners. */
async (drawing) => {
  document.body.innerHTML = drawing;
  await document.fonts.ready;
  const svg = document.querySelector("svg"),
    inverse = svg.getScreenCTM().inverse();
  const relative = (element) => inverse.multiply(element.getScreenCTM());
  const nodes = [...svg.querySelectorAll("g.node")].map((node) => {
    const outer = node.querySelector("g.outer-path"),
      b = outer.getBBox(),
      m = relative(outer);
    const a = new DOMPoint(b.x, b.y).matrixTransform(m),
      z = new DOMPoint(b.x + b.width, b.y + b.height).matrixTransform(m);
    return {
      name: node.querySelector("g.label.name").textContent,
      left: a.x,
      right: z.x,
      top: a.y,
      bottom: z.y,
    };
  });
  const paths = [...svg.querySelectorAll("path.relationshipLine")].map(
    (path) => {
      const d = path.getAttribute("d"),
        values = d.match(/[-+]?(?:\d*\.)?\d+(?:e[-+]?\d+)?/gi).map(Number);
      const id = path.getAttribute("data-id"),
        names = /^id_entity-(.*)-[0-9]+_entity-(.*)-[0-9]+_[0-9]+$/u.exec(id),
        m = relative(path),
        length = path.getTotalLength();
      if (!names) throw Error("Unknown source edge");
      const ports = ["start", "end"].map((side, index) => {
        const owner = nodes.find((node) => node.name === names[index + 1]);
        if (!owner) throw Error("Missing source owner");
        const at = index === 0 ? 0 : length,
          point = path.getPointAtLength(at).matrixTransform(m);
        const a = path
            .getPointAtLength(Math.max(0, at - 0.02))
            .matrixTransform(m),
          b = path
            .getPointAtLength(Math.min(length, at + 0.02))
            .matrixTransform(m);
        const distances = nodes
          .map((node) => ({
            name: node.name,
            distance: Math.hypot(
              Math.max(node.left - point.x, 0, point.x - node.right),
              Math.max(node.top - point.y, 0, point.y - node.bottom),
            ),
          }))
          .sort((a, b) => a.distance - b.distance);
        const local = path.getPointAtLength(at),
          parsed =
            index === 0
              ? { x: values[0], y: values[1] }
              : { x: values.at(-2), y: values.at(-1) };
        return {
          side,
          owner: owner.name,
          parsedLocal: parsed,
          actualLocal: { x: local.x, y: local.y },
          point: { x: point.x, y: point.y },
          gap: index === 0 ? point.x - owner.right : owner.left - point.x,
          relativeY:
            (point.y - (owner.top + owner.bottom) / 2) /
            (owner.bottom - owner.top),
          tangent: { x: b.x - a.x, y: b.y - a.y },
          nearest: distances[0],
          secondNearest: distances[1],
        };
      });
      return {
        id,
        d,
        matrix: { a: m.a, b: m.b, c: m.c, d: m.d, e: m.e, f: m.f },
        ports,
      };
    },
  );
  return {
    nodes,
    paths,
    physicalPtPerRootUnit:
      parseFloat(svg.getAttribute("width")) / svg.viewBox.baseVal.width,
  };
};
