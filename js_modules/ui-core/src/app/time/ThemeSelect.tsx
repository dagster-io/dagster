import {
  Button,
  DagsterTheme,
  Icon,
  IconName,
  Menu,
  MenuItem,
  Select,
} from '@dagster-io/ui-components';

import {useTerminalUnlocked} from '../../hillpointe/KonamiEgg';

interface Props {
  theme: DagsterTheme;
  onChange: (value: DagsterTheme) => void;
}

const THEME_OPTIONS: {key: DagsterTheme; label: string; icon: IconName}[] = [
  {
    key: DagsterTheme.Light,
    label: 'Light',
    icon: 'sun',
  },
  {
    key: DagsterTheme.Dark,
    label: 'Dark',
    icon: 'nightlight',
  },
  {
    key: DagsterTheme.System,
    label: 'Use system setting',
    icon: 'daemon',
  },
  {
    key: DagsterTheme.Custom1,
    label: 'Custom theme 1',
    icon: 'star',
  },
  {
    key: DagsterTheme.AlinosLight,
    label: 'Alinos light',
    icon: 'sun',
  },
  {
    key: DagsterTheme.AlinosDark,
    label: 'Alinos dark',
    icon: 'nightlight',
  },
  {
    key: DagsterTheme.Halloween,
    label: 'Halloween',
    icon: 'nightlight',
  },
  {
    key: DagsterTheme.Fall,
    label: 'Fall',
    icon: 'eco',
  },
  {
    key: DagsterTheme.Christmas,
    label: 'Christmas',
    icon: 'star',
  },
  {
    key: DagsterTheme.Frost,
    label: 'Frost',
    icon: 'water',
  },
  {
    key: DagsterTheme.Doomsday,
    label: 'Doomsday',
    icon: 'shield',
  },
  {
    key: DagsterTheme.Terminal,
    label: 'Terminal',
    icon: 'console',
  },
];

// Terminal is an easter egg: listed only for users who have unlocked it.
export const useThemeOptions = () => {
  const {unlocked} = useTerminalUnlocked();
  return THEME_OPTIONS.filter(({key}) => key !== DagsterTheme.Terminal || unlocked);
};

export const ThemeSelect = ({theme, onChange}: Props) => {
  const items = useThemeOptions();
  const activeItem = items.find(({key}) => key === theme);

  return (
    <Select<(typeof items)[0]>
      popoverProps={{
        position: 'bottom-right',
      }}
      filterable={false}
      activeItem={activeItem}
      items={items}
      itemRenderer={(item, props) => {
        return (
          <MenuItem
            active={props.modifiers.active}
            onClick={props.handleClick}
            key={item.key}
            text={item.label}
            style={{width: '300px'}}
            icon={item.icon as IconName}
          />
        );
      }}
      itemListRenderer={({renderItem, filteredItems}) => {
        const renderedItems = filteredItems.map(renderItem).filter(Boolean);
        return <Menu>{renderedItems}</Menu>;
      }}
      onItemSelect={(item) => onChange(item.key)}
    >
      <Button
        icon={<Icon name={activeItem?.icon as IconName} />}
        rightIcon={<Icon name="arrow_drop_down" />}
        style={{minWidth: '200px', display: 'flex', justifyContent: 'space-between'}}
      >
        {activeItem?.label}
      </Button>
    </Select>
  );
};
