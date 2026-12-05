(() => {
  const body = document.querySelector("tbody");
  const rows = [...body.rows];
  const order = document.getElementById("order");
  const method = document.getElementById("method");
  function show() {
    const key = order.value;
    const sorted = [...rows].sort(
      (a, b) => Number(a.dataset[key]) - Number(b.dataset[key]),
    );
    for (const row of sorted)
      row.hidden = Boolean(method.value && method.value !== row.dataset.method);
    body.replaceChildren(...sorted);
  }
  order.onchange = method.onchange = show;
})();
