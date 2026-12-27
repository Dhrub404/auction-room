export default function InitialsAvatar({ name = "?", color = "#F59E0B", size = "md" }) {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  const initials =
    parts.length >= 2
      ? `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
      : (parts[0]?.slice(0, 2) || "?").toUpperCase();

  const sizes = {
    sm: "w-8 h-8 text-xs",
    md: "w-11 h-11 text-sm",
    lg: "w-16 h-16 text-xl",
  };

  return (
    <div
      className={`${sizes[size] || sizes.md} rounded-full flex items-center justify-center font-bold text-slate-950 shrink-0 shadow-inner border border-white/20`}
      style={{ backgroundColor: color }}
      aria-hidden="true"
    >
      {initials}
    </div>
  );
}
