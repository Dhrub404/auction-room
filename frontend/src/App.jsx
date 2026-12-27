import { BrowserRouter, Route, Routes } from "react-router-dom";
import Footer from "./components/common/Footer";
import PlayerExplorerPage from "./pages/PlayerExplorerPage";

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen flex flex-col bg-arena-950 text-slate-100">
        <header className="border-b border-slate-800/80 bg-arena-900/90 backdrop-blur sticky top-0 z-40">
          <div className="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-400 to-amber-600 flex items-center justify-center font-black text-slate-950 text-sm">
                IA
              </div>
              <span className="font-bold tracking-tight text-white">IPL Auction Room</span>
            </div>
            <span className="text-xs text-slate-400">Phase 1 Preview</span>
          </div>
        </header>

        <main className="flex-1">
          <Routes>
            <Route path="*" element={<PlayerExplorerPage />} />
          </Routes>
        </main>

        <Footer />
      </div>
    </BrowserRouter>
  );
}
