import {DagsterTheme} from '@dagster-io/ui-components';
import {useEffect, useState} from 'react';

import styles from './css/KonamiEgg.module.css';
import {fetchEmailHash} from './useIsDeveloper';
import {useThemeState} from '../app/useThemeState';
import {useStateWithStorage} from '../hooks/useStateWithStorage';

// An easter egg. Typing the Konami code anywhere in the app throws confetti,
// shows a short note, and unlocks the hidden Terminal theme for the signed-in user.
// Purely cosmetic; delete this file and its two uses to remove it.

const CODE = [
  'ArrowUp',
  'ArrowUp',
  'ArrowDown',
  'ArrowDown',
  'ArrowLeft',
  'ArrowRight',
  'ArrowLeft',
  'ArrowRight',
  'b',
  'a',
];

// Saved in the browser under a hash of the user's email, so other people who
// sign in on the same browser don't get the theme. `user` is null until known.
export const useTerminalUnlocked = () => {
  const [user, setUser] = useState<string | null>(null);
  useEffect(() => {
    // Local development has no sign-in.
    if (process.env.NODE_ENV === 'development') {
      setUser('local');
      return;
    }
    let cancelled = false;
    fetchEmailHash().then((hash) => {
      if (!cancelled) {
        setUser(hash);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const [saved, setUnlocked] = useStateWithStorage(
    `hillpointe-terminal-unlocked:${user}`,
    (value: any) => value === true,
  );
  return {user, unlocked: user !== null && saved, setUnlocked};
};

const COLORS = ['#ff5f6d', '#ffc371', '#47e5a0', '#4fc3f7', '#b388ff'];

// Spread out by index rather than at random, so every burst looks the same.
const PIECES = Array.from({length: 60}, (_, i) => ({
  left: (i * 37 + 5) % 100, // vw
  color: COLORS[i % COLORS.length],
  duration: 2.5 + ((i * 7) % 10) / 5, // s
  delay: ((i * 13) % 10) / 10, // s
}));

export const KonamiEgg = () => {
  const {theme, setTheme} = useThemeState();
  const {user, unlocked, setUnlocked} = useTerminalUnlocked();
  const [showing, setShowing] = useState(false);

  // The only hint: a line for anyone who opens the browser console.
  useEffect(() => {
    console.info('↑ ↑ ↓ ↓ ← → ← → B A');
  }, []);

  // The chosen theme is saved per browser, so if someone else left Terminal on
  // here, put this user back on the default.
  useEffect(() => {
    if (user !== null && !unlocked && theme === DagsterTheme.Terminal) {
      setTheme(DagsterTheme.System);
    }
  }, [user, unlocked, theme, setTheme]);

  useEffect(() => {
    if (user === null) {
      return;
    }
    let position = 0;
    const onKey = (e: KeyboardEvent) => {
      const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      position = key === CODE[position] ? position + 1 : key === CODE[0] ? 1 : 0;
      if (position === CODE.length) {
        position = 0;
        setUnlocked(true);
        setTheme(DagsterTheme.Terminal);
        setShowing(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [user, setTheme, setUnlocked]);

  useEffect(() => {
    if (!showing) {
      return;
    }
    const timer = setTimeout(() => setShowing(false), 6000);
    return () => clearTimeout(timer);
  }, [showing]);

  if (!showing) {
    return null;
  }

  return (
    <>
      {PIECES.map((piece, i) => (
        <div
          key={i}
          className={styles.piece}
          style={{
            left: `${piece.left}vw`,
            background: piece.color,
            animationDuration: `${piece.duration}s`,
            animationDelay: `${piece.delay}s`,
          }}
        />
      ))}
      <div className={styles.note}>
        <strong>You found it.</strong>
        <span>Terminal theme unlocked. Find it under Settings.</span>
        <span className={styles.signature}>Gabriel Rechdan</span>
      </div>
    </>
  );
};
