import * as publicAPI from "./index";

/** The classic script in dist/zugumi.js runs in browser and WKWebView worlds. */
declare global {
  var Zugumi: typeof publicAPI;
}
Object.assign(globalThis, { Zugumi: publicAPI });
