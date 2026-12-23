import {MainNavigation} from '@shared/app/navigation/MainNavigation';
import clsx from 'clsx';
import {ReactNode, useContext} from 'react';

import {NavCollapseContext} from './NavCollapseProvider';
import styles from './css/AppContainer.module.css';
import {NavigationGroup} from './types';
import {FallLeaves} from '../../hillpointe/FallLeaves';
import {KonamiEgg} from '../../hillpointe/KonamiEgg';
import {Snowfall} from '../../hillpointe/Snowfall';
import {useReloadOnNewBuild, useReloadOnRemoteRefresh} from '../useReloadOnNewBuild';

interface Props {
  topGroups: NavigationGroup[];
  bottomGroups: NavigationGroup[];
  banner?: ReactNode;
  isFullScreenEnabled?: boolean;
  children: ReactNode;
}

export const AppContainer = (props: Props) => {
  const {topGroups, bottomGroups, banner, children, isFullScreenEnabled = false} = props;

  const {isCollapsed} = useContext(NavCollapseContext);
  useReloadOnNewBuild();
  useReloadOnRemoteRefresh();

  return (
    <div className={styles.container}>
      <div
        className={clsx(
          'hp-nav',
          styles.nav,
          isFullScreenEnabled ? styles.hidden : null,
          isCollapsed ? styles.collapsed : null,
        )}
      >
        <MainNavigation collapsed={isCollapsed} topGroups={topGroups} bottomGroups={bottomGroups} />
      </div>
      <div className={clsx('hp-main', styles.main, isFullScreenEnabled ? styles.fullScreen : null)}>
        <div>{banner}</div>
        <div className={styles.child}>{children}</div>
      </div>
      <FallLeaves />
      <Snowfall />
      <KonamiEgg />
    </div>
  );
};
