import {render} from '@testing-library/react';
import {Chart} from 'chart.js';

import {AssetValueGraph, AssetValueGraphData} from '../AssetValueGraph';

const renderGraph = (data: AssetValueGraphData) => {
  const {container} = render(
    <AssetValueGraph
      label="row_count"
      width="100%"
      data={data}
      xHover={null}
      onHoverX={() => {}}
    />,
  );
  const canvas = container.querySelector('canvas');
  if (!canvas) {
    throw new Error('Expected the graph to render a canvas');
  }
  const chart = Chart.getChart(canvas);
  if (!chart) {
    throw new Error('Expected a chart.js instance on the canvas');
  }
  return chart;
};

const tooltipTitleForPoint = (chart: Chart, index: number) => {
  chart.tooltip?.setActiveElements([{datasetIndex: 0, index}], {x: 0, y: 0});
  return chart.tooltip?.title;
};

describe('AssetValueGraph', () => {
  it('shows the partition key, not the point index, in the tooltip title', () => {
    const chart = renderGraph({
      xAxis: 'partition',
      minY: 1,
      maxY: 3,
      minXNumeric: 0,
      maxXNumeric: 2,
      values: [
        {x: '2024-01-01', xNumeric: 0, y: 1},
        {x: '2024-01-02', xNumeric: 1, y: 2},
        {x: 'üñíçødé-partition', xNumeric: 2, y: 3},
      ],
    });

    expect(tooltipTitleForPoint(chart, 0)).toEqual(['2024-01-01']);
    expect(tooltipTitleForPoint(chart, 1)).toEqual(['2024-01-02']);
    expect(tooltipTitleForPoint(chart, 2)).toEqual(['üñíçødé-partition']);
  });

  it('shows the formatted timestamp in the tooltip title when graphing over time', () => {
    const ms = Date.UTC(2024, 0, 2, 3, 4, 5);
    const chart = renderGraph({
      xAxis: 'time',
      minY: 5,
      maxY: 5,
      minXNumeric: ms,
      maxXNumeric: ms,
      values: [{x: ms, xNumeric: ms, y: 5}],
    });

    const title = tooltipTitleForPoint(chart, 0);
    expect(title).toHaveLength(1);
    expect(title?.[0]).not.toEqual(String(ms));
    expect(title?.[0]).toContain('2024');
  });
});
