import { html } from "lit";
import "@shoelace-style/shoelace/dist/components/button/button.js";

/** The link to the figure of the speed profiles (GLOSSARY.md), which
 *  `tc49 speed-profiles` writes into `ui/public`. */
export function speedProfiles() {
  return html`<sl-button
    class="speed-profiles"
    variant="text"
    size="small"
    href="/speed-profiles.pdf"
    target="_blank"
    rel="noopener"
    >Speed profiles</sl-button
  >`;
}
