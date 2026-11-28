/** Original holo-portraits for the Rebel Run cast, drawn from a small config. */
import { useId } from "react";
import type { Character, PortraitLook } from "../lib/crew";
import { DroidBot } from "./Art";

function shade(hex: string, amt: number): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const r = Math.max(0, Math.min(255, (n >> 16) + amt));
  const g = Math.max(0, Math.min(255, ((n >> 8) & 255) + amt));
  const b = Math.max(0, Math.min(255, (n & 255) + amt));
  return `#${((r << 16) | (g << 8) | b).toString(16).padStart(6, "0")}`;
}

const HAIR: Record<string, string> = {
  short: "M34 38 Q35 22 50 21 Q65 22 66 38 Q62 30 50 29 Q38 30 34 38Z",
  crop: "M35 36 Q36 23 50 22.5 Q64 23 65 36 Q60 29 50 28.5 Q40 29 35 36Z",
  bun: "M34 38 Q35 22 50 21 Q65 22 66 38 Q62 30 50 29 Q38 30 34 38Z",
  wild: "M33 38 L30 27 L38 29 L36 18 L44 24 L48 13 L52 23 L59 14 L59 25 L67 20 L64 30 L70 31 L66 38 Q60 30 50 29 Q40 30 33 38Z",
};
const HAIR_BACK = "M31 46 Q29 20 50 19 Q71 20 69 46 L71 68 Q64 62 62 50 Q60 31 50 30 Q40 31 38 50 Q36 62 29 68 Z";

function Human({ look }: { look: PortraitLook }) {
  const skin = look.skin ?? "#d9a98a";
  const skinDark = shade(skin, -28);
  const hair = look.hair ?? "#2a2230";
  const eyes = look.eyes ?? "#1b1a24";
  const hg = look.headgear ?? "none";
  return (
    <g>
      {/* shoulders */}
      <path d="M12 100 C14 77 31 69 50 69 C69 69 86 77 88 100 Z" fill={look.outfit} />
      <path d="M36 72 Q50 80 64 72" stroke={look.accent} strokeWidth="2.2" fill="none" opacity="0.9" />
      {hg === "spikes" && (
        <g fill={shade(look.outfit, 18)} stroke={look.accent} strokeWidth="1">
          <path d="M26 82 L35 52 L46 72 Z" />
          <path d="M74 82 L65 52 L54 72 Z" />
        </g>
      )}
      {hg === "hood" && <path d="M22 92 Q24 60 36 52 L64 52 Q76 60 78 92 Z" fill={shade(look.outfit, -12)} />}
      {/* hair behind */}
      {look.hairStyle === "long" && <path d={HAIR_BACK} fill={hair} />}
      {/* neck + ears + head */}
      <rect x="43" y="55" width="14" height="17" rx="5" fill={skinDark} />
      <ellipse cx="34.6" cy="44" rx="2.6" ry="4" fill={skinDark} />
      <ellipse cx="65.4" cy="44" rx="2.6" ry="4" fill={skinDark} />
      <ellipse cx="50" cy="42" rx="15.5" ry="18.5" fill={skin} />
      <ellipse cx="45" cy="34" rx="6" ry="4" fill="#fff" opacity="0.12" />
      {/* face */}
      {look.visor ? (
        <rect x="36.5" y="38" width="27" height="8" rx="3.5" fill={look.visor} style={{ filter: `drop-shadow(0 0 3px ${look.visor})` }} />
      ) : (
        <>
          <path d="M40.5 38.6 Q44 37 47 38.4 M53 38.4 Q56 37 59.5 38.6" stroke={shade(hair, -10)} strokeWidth="1.3" fill="none" strokeLinecap="round" />
          <ellipse cx="44" cy="43" rx="1.9" ry="2.2" fill={eyes} />
          <ellipse cx="56" cy="43" rx="1.9" ry="2.2" fill={eyes} />
          <circle cx="44.6" cy="42.3" r="0.6" fill="#fff" />
          <circle cx="56.6" cy="42.3" r="0.6" fill="#fff" />
        </>
      )}
      <path d="M49 45 Q50 49 48.6 50" stroke={skinDark} strokeWidth="1" fill="none" strokeLinecap="round" />
      {look.beard ? (
        <path d="M35.5 45 Q36.5 63 50 65 Q63.5 63 64.5 45 Q61 56 55 55.5 Q50 53.8 45 55.5 Q39 56 35.5 45Z" fill={look.beard} />
      ) : (
        <path d="M45.2 53.4 Q50 56 54.8 53.4" stroke={shade(skin, -55)} strokeWidth="1.2" fill="none" strokeLinecap="round" />
      )}
      {look.scar && <path d="M55.5 34.5 L59.5 47" stroke="#a5504a" strokeWidth="1.2" strokeLinecap="round" opacity="0.85" />}
      {/* hair on top */}
      {look.hairStyle && HAIR[look.hairStyle] && hg !== "helmet" && hg !== "horned" && <path d={HAIR[look.hairStyle]} fill={hair} />}
      {look.hairStyle === "bun" && <circle cx="50" cy="17.5" r="5.2" fill={hair} />}
      {/* headgear */}
      {hg === "hood" && <path d="M29.5 52 Q27 21 50 17 Q73 21 70.5 52 L66.5 52 Q67 29 50 26.5 Q33 29 33.5 52 Z" fill={shade(look.outfit, -6)} />}
      {hg === "horned" && (
        <g>
          <path d="M33 39 Q33.5 19.5 50 18.5 Q66.5 19.5 67 39 Q58 33 50 33 Q42 33 33 39Z" fill="#6b5b4b" stroke="#3d3229" strokeWidth="1" />
          <path d="M34 30 Q22 26 20 12 Q28 22 37 24 Z" fill="#e8dcc0" />
          <path d="M66 30 Q78 26 80 12 Q72 22 63 24 Z" fill="#e8dcc0" />
          <circle cx="50" cy="25" r="2.2" fill={look.accent} />
        </g>
      )}
      {hg === "helmet" && (
        <path d="M32.5 47 Q31 19 50 17.5 Q69 19 67.5 47 L64.5 48.5 L64.5 37 Q50 33.5 35.5 37 L35.5 48.5 Z" fill={look.outfit} stroke={shade(look.outfit, -40)} strokeWidth="1" />
      )}
      {hg === "cap" && (
        <g>
          <path d="M33 31 Q50 17 67 31 L68 34 L32 34 Z" fill={look.outfit} />
          <path d="M29 34 L71 34 L66 37.5 L34 37.5 Z" fill={shade(look.outfit, -15)} />
          <circle cx="50" cy="27.5" r="2.6" fill={look.accent} />
        </g>
      )}
      {hg === "fur" && (
        <ellipse cx="50" cy="42" rx="19.5" ry="22.5" fill="none" stroke="#eef6ff" strokeWidth="6" strokeDasharray="2.2 1.4" />
      )}
      {hg === "bandana" && (
        <g>
          <path d="M34.5 31 Q50 25.5 65.5 31 L65.5 35 Q50 29.5 34.5 35 Z" fill={look.accent} />
          <path d="M65 33 L72 38 L68 31 Z" fill={look.accent} />
        </g>
      )}
      {hg === "headset" && (
        <g stroke="#2a2f40" strokeWidth="2.2" fill="none">
          <path d="M33.5 44 Q33 20 50 19.5 Q67 20 66.5 44" />
          <circle cx="33.5" cy="44.5" r="3.4" fill="#2a2f40" />
          <path d="M33.5 47 Q36 54 44 54" stroke={look.accent} strokeWidth="1.4" />
        </g>
      )}
      {hg === "tiara" && <path d="M39 24 L42.5 18.5 L46 23 L50 15.5 L54 23 L57.5 18.5 L61 24 Z" fill={look.accent} stroke="#fff" strokeWidth="0.6" />}
      {hg === "spikes" && (
        <path d="M35.5 27 L37.5 9 L42 22 L46 5 L50 20 L54 5 L58 22 L62.5 9 L64.5 27 Q50 22 35.5 27Z" fill={look.accent} stroke={shade(look.accent, -60)} strokeWidth="0.8" />
      )}
      <ellipse cx="50" cy="62" rx="9" ry="2" fill="#000" opacity="0.12" />
    </g>
  );
}

function Hunter({ look }: { look: PortraitLook }) {
  return (
    <g>
      <path d="M14 100 L24 72 L40 66 L60 66 L76 72 L86 100 Z" fill={shade(look.outfit, -20)} />
      <path d="M30 76 L22 96 M70 76 L78 96" stroke={look.outfit} strokeWidth="4" strokeLinecap="round" />
      <path d="M50 22 L50 10 M42 24 L36 14 M58 24 L64 14" stroke={look.outfit} strokeWidth="2" strokeLinecap="round" />
      <circle cx="50" cy="9" r="2.2" fill={look.accent} />
      <path d="M28 32 L72 32 L78 47 L67 64 L33 64 L22 47 Z" fill={look.outfit} stroke={shade(look.outfit, -45)} strokeWidth="1.2" />
      <path d="M28 32 L72 32 L68 38 L32 38 Z" fill={shade(look.outfit, 25)} />
      <rect x="34" y="43" width="32" height="6" rx="3" fill="#120406" />
      <rect x="36" y="44.5" width="28" height="3" rx="1.5" fill={look.accent} style={{ filter: `drop-shadow(0 0 4px ${look.accent})` }} />
      <path d="M38 56 L62 56 M42 59.5 L58 59.5" stroke={shade(look.outfit, -40)} strokeWidth="1.4" />
    </g>
  );
}

function Machine({ look, id }: { look: PortraitLook; id: string }) {
  return (
    <g>
      <defs>
        <radialGradient id={`core${id}`} cx="0.5" cy="0.45" r="0.6">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.3" stopColor={look.accent} />
          <stop offset="1" stopColor={look.outfit} />
        </radialGradient>
      </defs>
      <circle cx="50" cy="48" r="30" fill="none" stroke={look.accent} strokeWidth="2" strokeDasharray="6 4" opacity="0.7" />
      <circle cx="50" cy="48" r="23" fill="none" stroke={shade(look.accent, -40)} strokeWidth="5" />
      <circle cx="50" cy="48" r="16" fill={`url(#core${id})`} />
      <path d="M47 34 L53 44 L47 46 L54 60" stroke="#fff" strokeWidth="1.8" fill="none" strokeLinejoin="round" />
      <path d="M20 84 Q50 70 80 84" stroke={look.accent} strokeWidth="2" fill="none" opacity="0.5" />
      <path d="M14 92 Q50 76 86 92" stroke={look.accent} strokeWidth="1.5" fill="none" opacity="0.35" />
    </g>
  );
}

export function Portrait({ c, size = 64, dim = false }: { c: Character; size?: number; dim?: boolean }) {
  const id = useId().replace(/:/g, "");
  const ring = c.faction === "dominion" ? "#ff4d64" : c.faction === "droid" ? "var(--blade)" : "#ff8a3d";
  const bgInner = c.faction === "dominion" ? "#4a0f1d" : c.faction === "droid" ? "#0d2a3a" : "#1d2a55";
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label={dim ? "Unknown character" : c.name}
      className="portrait" style={{ opacity: dim ? 0.55 : 1 }}>
      <defs>
        <radialGradient id={`bg${id}`} cx="0.5" cy="0.4" r="0.7">
          <stop offset="0" stopColor={bgInner} />
          <stop offset="1" stopColor="#05060f" />
        </radialGradient>
        <clipPath id={`clip${id}`}><circle cx="50" cy="50" r="47" /></clipPath>
        <pattern id={`scan${id}`} width="4" height="4" patternUnits="userSpaceOnUse">
          <rect width="4" height="1" fill="#fff" opacity="0.06" />
        </pattern>
      </defs>
      <circle cx="50" cy="50" r="47" fill={`url(#bg${id})`} />
      <g clipPath={`url(#clip${id})`} style={dim ? { filter: "brightness(0) opacity(0.6)" } : undefined}>
        {c.look.kind === "human" && <Human look={c.look} />}
        {c.look.kind === "droid-hunter" && <Hunter look={c.look} />}
        {c.look.kind === "machine" && <Machine look={c.look} id={id} />}
        {c.look.kind === "droid-orb" && (
          <g transform="translate(14 12) scale(1.12)"><DroidBot size={64} /></g>
        )}
        <rect width="100" height="100" fill={`url(#scan${id})`} />
      </g>
      {dim && <text x="50" y="60" textAnchor="middle" fontSize="28" fontFamily="Oxanium" fontWeight="800" fill="#59627f">?</text>}
      <circle cx="50" cy="50" r="47" fill="none" stroke={dim ? "#2b3150" : ring} strokeWidth="2.5" opacity="0.9" />
    </svg>
  );
}
