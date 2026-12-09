import {USER_IDLE_AFTER, isUserIdle, subscribeToUserActivity} from '../userActivity';

jest.useFakeTimers();

describe('userActivity', () => {
  let visibilityState: DocumentVisibilityState = 'visible';
  const setVisibility = (next: DocumentVisibilityState) => {
    visibilityState = next;
    document.dispatchEvent(new Event('visibilitychange'));
  };

  const unsubscribes: (() => void)[] = [];
  const subscribe = (callback: () => void = jest.fn()) => {
    const unsubscribe = subscribeToUserActivity(callback);
    unsubscribes.push(unsubscribe);
    return unsubscribe;
  };

  const goIdle = () => jest.advanceTimersByTime(USER_IDLE_AFTER);

  beforeEach(() => {
    visibilityState = 'visible';
    jest.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibilityState);
  });

  afterEach(() => {
    unsubscribes.splice(0).forEach((unsubscribe) => unsubscribe());
    jest.restoreAllMocks();
  });

  it('is idle after a minute without input', () => {
    subscribe();
    jest.advanceTimersByTime(USER_IDLE_AFTER - 1);
    expect(isUserIdle()).toBe(false);
    jest.advanceTimersByTime(1);
    expect(isUserIdle()).toBe(true);
  });

  it.each(['click', 'keydown', 'wheel', 'touchmove', 'popstate'])(
    'counts %s as input, and notifies only when it ends an idle period',
    (type) => {
      const callback = jest.fn();
      subscribe(callback);
      window.dispatchEvent(new Event(type));
      expect(callback).not.toHaveBeenCalled();
      goIdle();
      window.dispatchEvent(new Event(type));
      expect(callback).toHaveBeenCalledTimes(1);
      expect(isUserIdle()).toBe(false);
    },
  );

  it.each(['scroll', 'mousemove', 'pointermove'])('ignores %s', (type) => {
    const callback = jest.fn();
    subscribe(callback);
    goIdle();
    window.dispatchEvent(new Event(type));
    expect(callback).not.toHaveBeenCalled();
    expect(isUserIdle()).toBe(true);
  });

  it('sees input whose propagation is stopped', () => {
    const callback = jest.fn();
    subscribe(callback);
    goIdle();
    const button = document.createElement('button');
    button.addEventListener('click', (e) => e.stopPropagation());
    document.body.appendChild(button);
    button.click();
    button.remove();
    expect(callback).toHaveBeenCalledTimes(1);
  });

  it('counts the window gaining focus, but not focus moving between elements', () => {
    const callback = jest.fn();
    subscribe(callback);
    goIdle();
    const input = document.createElement('input');
    document.body.appendChild(input);
    input.dispatchEvent(new FocusEvent('focus'));
    input.remove();
    expect(callback).not.toHaveBeenCalled();
    window.dispatchEvent(new FocusEvent('focus'));
    expect(callback).toHaveBeenCalledTimes(1);
  });

  it('notifies whenever the tab becomes visible, and counts it as input', () => {
    const callback = jest.fn();
    subscribe(callback);
    setVisibility('hidden');
    expect(callback).not.toHaveBeenCalled();
    setVisibility('visible');
    expect(callback).toHaveBeenCalledTimes(1);
    goIdle();
    setVisibility('visible');
    expect(callback).toHaveBeenCalledTimes(2);
    expect(isUserIdle()).toBe(false);
  });

  it('starts the idle clock when the first subscriber arrives', () => {
    subscribe()();
    goIdle();
    expect(isUserIdle()).toBe(true);
    subscribe();
    expect(isUserIdle()).toBe(false);
  });

  it('keeps notifying other subscribers after one unsubscribes', () => {
    const first = jest.fn();
    const second = jest.fn();
    const unsubscribeFirst = subscribe(first);
    subscribe(second);
    unsubscribeFirst();
    unsubscribeFirst();
    goIdle();
    window.dispatchEvent(new Event('click'));
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it('keeps notifying other subscribers when one throws', () => {
    const error = new Error('test error');
    const consoleError = jest.spyOn(console, 'error').mockImplementation(() => {});
    const second = jest.fn();
    subscribe(() => {
      throw error;
    });
    subscribe(second);
    goIdle();
    window.dispatchEvent(new Event('click'));
    expect(second).toHaveBeenCalledTimes(1);
    expect(consoleError).toHaveBeenCalledWith('Error in user activity callback', error);
  });

  it('does not notify a subscriber added during notification until the next one', () => {
    const added = jest.fn();
    let didAdd = false;
    subscribe(() => {
      if (!didAdd) {
        didAdd = true;
        subscribe(added);
      }
    });
    goIdle();
    window.dispatchEvent(new Event('click'));
    expect(added).not.toHaveBeenCalled();
    goIdle();
    window.dispatchEvent(new Event('click'));
    expect(added).toHaveBeenCalledTimes(1);
  });

  it('removes every listener once the last subscriber leaves', () => {
    const spies = [window, document].map((target) => ({
      add: jest.spyOn(target, 'addEventListener'),
      remove: jest.spyOn(target, 'removeEventListener'),
    }));
    const unsubscribeFirst = subscribe();
    const unsubscribeSecond = subscribe();
    unsubscribeFirst();
    spies.forEach(({remove}) => expect(remove).not.toHaveBeenCalled());
    unsubscribeSecond();
    spies.forEach(({add, remove}) => {
      expect(add).toHaveBeenCalled();
      expect(remove.mock.calls).toEqual(add.mock.calls);
    });
  });
});
