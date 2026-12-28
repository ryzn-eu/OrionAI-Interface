// GitHub Pages serves locale directories and uses 404.html for long-tail ISO tags.
(async () => {
  if (/^\/[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}\/?$/i.test(location.pathname)) {
    try {
      const response = await fetch("/index.html", { cache: "no-cache" });
      if (!response.ok) throw Error();
      const page = await response.text();
      document.open();
      document.write(page);
      document.close();
      return;
    } catch {}
  }
  location.replace("/" + location.search + location.hash);
})();
