export default function CountdownRing({ secondsLeft, totalSeconds, isPaused }) {
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const progress = totalSeconds > 0 ? Math.max(0, Math.min(1, secondsLeft / totalSeconds)) : 0;
  const offset = circumference * (1 - progress);
  const urgent = !isPaused && secondsLeft <= 3 && secondsLeft > 0;

  return (
    <div className="relative w-20 h-20 flex items-center justify-center shrink-0">
      <svg className="w-20 h-20 -rotate-90" viewBox="0 0 80 80">
        <circle
          cx="40"
          cy="40"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="6"
          className="text-slate-800"
        />
        <circle
          cx="40"
          cy="40"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className={`transition-all duration-150 ${
            isPaused ? "text-slate-500" : urgent ? "text-red-500" : "text-amber-400"
          }`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span
          className={`text-xl font-black tabular-nums ${
            isPaused ? "text-slate-400 text-xs" : urgent ? "text-red-400 animate-pulse" : "text-white"
          }`}
        >
          {isPaused ? "PAUSED" : Math.ceil(secondsLeft)}
        </span>
      </div>
    </div>
  );
}
