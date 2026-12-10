/** Independently read the actual saved SVG, without layout helpers. */
() => {
  const svg = document.querySelector("svg"),
    inverse = svg.getScreenCTM().inverse();
  const box = (el) => {
    const b = el.getBBox(),
      m = inverse.multiply(el.getScreenCTM()),
      p = new DOMPoint(b.x, b.y).matrixTransform(m),
      q = new DOMPoint(b.x + b.width, b.y + b.height).matrixTransform(m);
    return { left: p.x, top: p.y, right: q.x, bottom: q.y };
  };
  const nodes = [...svg.querySelectorAll("g.node")].map((n) => ({
    id: n.id,
    name: n.querySelector("g.label.name").textContent,
    ...box(n.querySelector("g.outer-path")),
    stroke: Math.max(
      ...[...n.querySelectorAll("g.outer-path path")].map(
        (p) =>
          parseFloat(getComputedStyle(p).strokeWidth) *
          Math.hypot(
            inverse.multiply(p.getScreenCTM()).a,
            inverse.multiply(p.getScreenCTM()).b,
          ),
      ),
    ),
  }));
  const paths = [...svg.querySelectorAll("path.relationshipLine")].map(
    (path) => {
      const m = inverse.multiply(path.getScreenCTM()),
        tokens = path
          .getAttribute("d")
          .match(/[ML]|[-+]?(?:\d*\.)?\d+(?:e[-+]?\d+)?/gi),
        points = [];
      for (let i = 0; i < tokens.length; i += 3) {
        if (!["M", "L"].includes(tokens[i]))
          throw Error("Nonlinear prototype path");
        const p = new DOMPoint(
          Number(tokens[i + 1]),
          Number(tokens[i + 2]),
        ).matrixTransform(m);
        points.push({ x: p.x, y: p.y });
      }
      return {
        id: path.getAttribute("data-id"),
        stroke:
          parseFloat(getComputedStyle(path).strokeWidth) * Math.hypot(m.a, m.b),
        points,
      };
    },
  );
  const contact = (a, b, n, pad) => {
    let lo = 0,
      hi = 1;
    for (const [key, min, max] of [
      ["x", n.left - pad, n.right + pad],
      ["y", n.top - pad, n.bottom + pad],
    ]) {
      const d = b[key] - a[key];
      if (Math.abs(d) < 1e-9) {
        if (a[key] < min || a[key] > max) return false;
        continue;
      }
      let t0 = (min - a[key]) / d,
        t1 = (max - a[key]) / d;
      if (t0 > t1) [t0, t1] = [t1, t0];
      lo = Math.max(lo, t0);
      hi = Math.min(hi, t1);
      if (lo > hi) return false;
    }
    return true;
  };
  const traversals = [],
    endpointContacts = [];
  for (const path of paths)
    for (const node of nodes)
      for (let i = 1; i < path.points.length; i++)
        if (
          contact(
            path.points[i - 1],
            path.points[i],
            node,
            (node.stroke + path.stroke) / 2,
          )
        ) {
          const a = path.points[i - 1],
            b = path.points[i],
            tol = 0.001,
            atStart =
              i === 1 &&
              a.x >= node.right - tol &&
              a.x <= node.right + (node.stroke + path.stroke) / 2 + tol &&
              a.y > node.top &&
              a.y < node.bottom &&
              b.x > a.x &&
              Math.abs(a.y - b.y) <= tol;
          const atEnd =
            i === path.points.length - 1 &&
            b.x <= node.left + tol &&
            b.x >= node.left - (node.stroke + path.stroke) / 2 - tol &&
            b.y > node.top &&
            b.y < node.bottom &&
            b.x > a.x &&
            Math.abs(a.y - b.y) <= tol;
          (atStart || atEnd ? endpointContacts : traversals).push({
            path: path.id,
            node: node.name,
            segment: i,
            atStart,
            atEnd,
          });
        }
  const boxesTouch = (a, b, pad = 0) =>
    Math.min(a.right + pad, b.right) - Math.max(a.left - pad, b.left) > 0.001 &&
    Math.min(a.bottom + pad, b.bottom) - Math.max(a.top - pad, b.top) > 0.001;
  const tableContacts = [];
  for (let i = 0; i < nodes.length; i++)
    for (let j = i + 1; j < nodes.length; j++)
      if (
        boxesTouch(nodes[i], nodes[j], (nodes[i].stroke + nodes[j].stroke) / 2)
      )
        tableContacts.push([nodes[i].name, nodes[j].name]);
  const root = svg.viewBox.baseVal;
  const endpointOwners = paths.map((path) => ({
    id: path.id,
    owners: [path.points[0], path.points.at(-1)].map((p) => {
      const nearest = nodes
        .map((n) => ({
          name: n.name,
          distance: Math.hypot(
            Math.max(n.left - p.x, 0, p.x - n.right),
            Math.max(n.top - p.y, 0, p.y - n.bottom),
          ),
        }))
        .sort((a, b) => a.distance - b.distance);
      return {
        owner: nearest[0].name,
        distance: nearest[0].distance,
        secondDistance: nearest[1].distance,
      };
    }),
  }));
  return {
    traversals,
    endpointContacts,
    tableContacts,
    endpointOwners,
    nodes,
    paths,
    viewBox: { x: root.x, y: root.y, width: root.width, height: root.height },
  };
};
