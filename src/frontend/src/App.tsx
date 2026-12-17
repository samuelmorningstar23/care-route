import { Route, Routes } from "react-router-dom";
import { TopBar } from "./components";
import { Home } from "./pages/Home";
import { RecordPage } from "./pages/RecordPage";
import { Records } from "./pages/Records";
import { About } from "./pages/About";

export function App() {
  return (
    <>
      <TopBar />
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/record/:id" element={<RecordPage />} />
          <Route path="/records" element={<Records />} />
          <Route path="/about" element={<About />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </main>
    </>
  );
}
