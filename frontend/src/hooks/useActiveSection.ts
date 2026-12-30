import { useEffect, useState } from 'react';

/** The id of the section being read, for a table of contents. `ids` must not change between renders. */
export function useActiveSection(ids: readonly string[]): string | null {
  const [active, setActive] = useState<string | null>(ids[0] ?? null);
  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(
      (entries) => {
        const entered = entries.find((entry) => entry.isIntersecting);
        if (entered) setActive(entered.target.id);
      },
      // A thin band near the top of the screen: whichever section crosses it is being read.
      { rootMargin: '-20% 0px -75% 0px' },
    );
    for (const id of ids) {
      const section = document.getElementById(id);
      if (section) observer.observe(section);
    }
    return () => observer.disconnect();
  }, [ids]);
  return active;
}
