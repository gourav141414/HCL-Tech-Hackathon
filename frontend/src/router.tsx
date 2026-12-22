import { useEffect, useState, type AnchorHTMLAttributes, type MouseEvent } from "react";

/** The current page address. A few pages do not need a routing library. */
export function usePath(): string {
  const [address, setAddress] = useState(currentAddress);
  useEffect(() => {
    const update = () => setAddress(currentAddress());
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  return address.split("?")[0]!;
}

// Includes the part after "?", so a new question also redraws the page.
const currentAddress = () => window.location.pathname + window.location.search;

export function goTo(path: string) {
  window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
  window.scrollTo(0, 0);
}

export function Link({ href, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  const follow = (event: MouseEvent) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // let the browser open a tab
    event.preventDefault();
    goTo(href);
  };
  return <a href={href} onClick={follow} {...rest} />;
}
