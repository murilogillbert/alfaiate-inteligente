const params = new URLSearchParams(location.search);
if (params.get("key")) {
  const script = document.createElement("script");
  script.src = "/widget.js";
  script.dataset.storeKey = params.get("key");
  script.dataset.productId = params.get("product") || "";
  if (params.get("inline")) script.dataset.target = "#virfi";
  for (const name of ["color", "text", "position", "bottom", "hint"]) {
    if (params.get(name)) script.dataset[name] = params.get(name);
  }
  document.body.append(script);
  document.querySelector("[name=key]").value = params.get("key");
  document.querySelector("[name=product]").value = params.get("product") || "";
}
