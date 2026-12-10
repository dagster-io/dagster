// Tracks whether the user has interacted with this tab recently, so pollers can slow down when not.

export const USER_IDLE_AFTER = 60000;

// No `scroll` or `mousemove`: the app scrolls itself (e.g. live logs) and a passing cursor isn't use.
// `click` over `pointerdown`, so that work done on waking runs after any navigation the click causes.
const INPUT_EVENTS = ['click', 'keydown', 'wheel', 'touchmove', 'popstate'] as const;
const INPUT_LISTENER_OPTIONS = {capture: true, passive: true};

let lastInputAt = Date.now();
const callbacks = new Set<() => void>();

// A copy, so that a callback subscribed during notification waits for the next one.
const notify = () =>
  Array.from(callbacks).forEach((callback) => {
    try {
      callback();
    } catch (e) {
      console.error('Error in user activity callback', e);
    }
  });

const onInput = () => {
  const wasIdle = isUserIdle();
  lastInputAt = Date.now();
  if (wasIdle) {
    notify();
  }
};

const onVisibilityChange = () => {
  if (document.visibilityState !== 'hidden') {
    lastInputAt = Date.now();
    notify();
  }
};

const addListeners = () => {
  INPUT_EVENTS.forEach((event) => window.addEventListener(event, onInput, INPUT_LISTENER_OPTIONS));
  // Without capture, so that only the window gaining focus counts, not elements within it.
  window.addEventListener('focus', onInput);
  document.addEventListener('visibilitychange', onVisibilityChange);
};

const removeListeners = () => {
  INPUT_EVENTS.forEach((event) =>
    window.removeEventListener(event, onInput, INPUT_LISTENER_OPTIONS),
  );
  window.removeEventListener('focus', onInput);
  document.removeEventListener('visibilitychange', onVisibilityChange);
};

export function isUserIdle() {
  return Date.now() - lastInputAt >= USER_IDLE_AFTER;
}

/**
 * Calls `callback` when input ends an idle period, and whenever the tab becomes visible.
 * Input is only observed while there is at least one subscriber.
 */
export function subscribeToUserActivity(callback: () => void) {
  if (callbacks.size === 0) {
    // Nothing was listening before now, so start the idle clock from here.
    lastInputAt = Date.now();
    addListeners();
  }
  callbacks.add(callback);
  return () => {
    if (callbacks.delete(callback) && callbacks.size === 0) {
      removeListeners();
    }
  };
}
