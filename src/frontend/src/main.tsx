import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
// Self-hosted fonts, one family per script. Each file is split by unicode-range, so the
// browser only downloads a script's font when text in that script is on the page.
import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-telugu/wdth.css";
import "@fontsource-variable/anek-devanagari/wdth.css";
import "@fontsource-variable/anek-bangla/wdth.css";
import "@fontsource-variable/anek-gujarati/wdth.css";
import "@fontsource-variable/anek-gurmukhi/wdth.css";
import "@fontsource-variable/anek-kannada/wdth.css";
import "@fontsource-variable/anek-malayalam/wdth.css";
import "@fontsource-variable/anek-odia/wdth.css";
import "@fontsource-variable/anek-tamil/wdth.css";
import "@fontsource-variable/noto-nastaliq-urdu/wght.css";
import "@fontsource-variable/noto-sans-meetei-mayek/wght.css";
import "@fontsource-variable/noto-sans-ol-chiki/wght.css";
import "./styles.css";
import "./station.css";
import "./pages.css";
import { I18nProvider, initialLang, loadTable } from "./i18n";
import { App } from "./App";

const lang = initialLang();
// Load the remembered language before the first paint, so a reload does not flash English.
loadTable(lang).finally(() => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <BrowserRouter>
        <I18nProvider initial={lang}>
          <App />
        </I18nProvider>
      </BrowserRouter>
    </StrictMode>
  );
});
