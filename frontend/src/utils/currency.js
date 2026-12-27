/**
 * Format an integer amount in Lakhs into ₹ Cr / ₹ L display string.
 * Examples: 200 -> "₹2 Cr", 150 -> "₹1.5 Cr", 75 -> "₹75 L", 12000 -> "₹120 Cr"
 */
export function formatLakhs(lakhs) {
  if (lakhs == null || Number.isNaN(Number(lakhs))) return "₹0 L";
  const val = Number(lakhs);
  if (val >= 100) {
    const cr = val / 100;
    const formatted = Number.isInteger(cr) ? cr.toString() : cr.toFixed(2).replace(/\.?0+$/, "");
    return `₹${formatted} Cr`;
  }
  return `₹${val} L`;
}
