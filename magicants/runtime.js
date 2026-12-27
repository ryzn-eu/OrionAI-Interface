import React from "react";
import { createRoot } from "react-dom/client";
import bytes from "./engine.wasm";
const engine = new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports;
const Rust = {
  percent: engine.percent,
  money: engine.round_money,
  hash(text) {
    return (
      new TextEncoder()
        .encode(String(text))
        .reduce(engine.hash_step, 2166136261) >>> 0
    );
  },
};
let initial;
function useCloudState(defaultState) {
  const [value, setValue] = React.useState(() =>
    initial === undefined ? defaultState : initial,
  );
  const last = React.useRef(value);
  React.useEffect(() => {
    if (last.current !== value) {
      last.current = value;
      parent.postMessage({ kind: "save", value }, "*");
    }
  }, [value]);
  return [value, setValue];
}
window.Orion = {
  React,
  Rust,
  useCloudState,
  mount(App, data) {
    if (data !== null) initial = data;
    createRoot(document.getElementById("root"), {
      onUncaughtError: (e) =>
        parent.postMessage({ kind: "error", message: String(e) }, "*"),
    }).render(React.createElement(App));
  },
};
