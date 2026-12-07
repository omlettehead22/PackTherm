// The engine the app runs studies on: the PackTherm server (packtherm serve),
// or PackTherm itself running in the page (the public site, with no server).
import { api } from "../api";
import type { CellCheck, CellProfile, Study, StudyCheck } from "../types";
import { browserEngine } from "./browser";
import { ENGINE } from "./config";

export interface Checks {
  kind: "server" | "browser";
  checkCell: (cell: unknown) => Promise<CellCheck>;
  checkStudy: (study: Study) => Promise<StudyCheck>;
  profileCell: (cell: unknown) => Promise<CellProfile>; // v0.9.0: your own cell's profile
}

export const serverChecks: Checks = {
  kind: "server",
  checkCell: api.checkCell,
  checkStudy: api.checkStudy,
  profileCell: api.profileCell,
};

export const engine: Checks =
  ENGINE === "browser"
    ? {
        kind: "browser",
        checkCell: (c) => browserEngine.checkCell(c),
        checkStudy: (s) => browserEngine.checkStudy(s),
        profileCell: (c) => browserEngine.profileCell(c),
      }
    : serverChecks;

export { browserEngine, ENGINE };
