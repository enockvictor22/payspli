export default function BrandLogo({ tone = "dark", size = "compact", className = "" }) {
  return (
    <img
      className={`brand-logo brand-logo--${size}${className ? ` ${className}` : ""}`}
      src={tone === "light" ? "/paysplit-logo-light.png" : "/paysplit-logo-dark.png"}
      alt="PaySplit"
    />
  );
}
