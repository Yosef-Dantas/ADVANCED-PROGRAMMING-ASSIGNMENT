import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

try { document.documentElement.dataset.theme = localStorage.getItem("vigia-tema") === "dark" ? "dark" : "light"; } catch (_) { document.documentElement.dataset.theme = "light"; }

createRoot(document.getElementById("root")).render(<App />);
