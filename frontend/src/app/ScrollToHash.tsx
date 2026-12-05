import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/** React Router doesn't scroll to `#anchors` on navigation; this does. */
export function ScrollToHash() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    if (hash) {
      document.getElementById(hash.slice(1))?.scrollIntoView();
    } else {
      window.scrollTo(0, 0);
    }
  }, [pathname, hash]);

  return null;
}
