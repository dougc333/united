import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles/index.css";
import "./styles/editor.css";
import "./styles/review.css";

createRoot(document.getElementById("root")!).render(<App />);
