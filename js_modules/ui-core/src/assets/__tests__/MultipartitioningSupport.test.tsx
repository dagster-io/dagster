import {AssetPartitionStatus} from '../AssetPartitionStatus';
import {mergedRanges, partitionDefinitionsEqual} from '../MultipartitioningSupport';
import {Range} from '../usePartitionHealthData';

describe('multipartitioning support', () => {
  it('distinguishes dimensions backed by different dynamic partition definitions', () => {
    const definition = (dynamicPartitionsDefinitionName: string) => ({
      description: 'Dynamic partitions',
      dimensionTypes: [{name: 'region', dynamicPartitionsDefinitionName}],
    });
    expect(partitionDefinitionsEqual(definition('sales'), definition('warehouses'))).toBe(false);
  });

  describe('mergedRanges', () => {
    const KEYS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'];
    const A_I: Range = {
      start: {idx: 0, key: 'A'},
      end: {idx: 8, key: 'I'},
      value: [AssetPartitionStatus.MATERIALIZED],
    };
    const A_I_Partial: Range = {
      ...A_I,
      value: [AssetPartitionStatus.MATERIALIZED, AssetPartitionStatus.MISSING],
    };
    const B_E: Range = {
      start: {idx: 1, key: 'B'},
      end: {idx: 4, key: 'E'},
      value: [AssetPartitionStatus.MATERIALIZED],
    };
    const G_I: Range = {
      start: {idx: 6, key: 'G'},
      end: {idx: 8, key: 'I'},
      value: [AssetPartitionStatus.MATERIALIZED],
    };

    it('merges two [A...I] range set into one [A...I] range set', () => {
      expect(mergedRanges(KEYS, [[A_I], [A_I]])).toEqual([A_I]);
    });

    it('merges two [A...I] partial range sets into one [A...I] partial range set', () => {
      expect(mergedRanges(KEYS, [[A_I_Partial], [A_I_Partial]])).toEqual([A_I_Partial]);
    });

    it('does not throw errors if an empty set is passed', () => {
      expect(mergedRanges(KEYS, [])).toEqual([]);
    });

    it('does not throw errors if ranges refer to indexes beyond the length of KEYS (dynamic partitions, partially refreshed data)', () => {
      expect(
        mergedRanges(KEYS, [
          [
            {
              start: {idx: 0, key: 'A'},
              end: {idx: 4, key: 'E'},
              value: [AssetPartitionStatus.MATERIALIZED],
            },
            {
              start: {idx: 6, key: 'G'},
              end: {idx: 7, key: 'H'},
              value: [AssetPartitionStatus.MATERIALIZED],
            },
          ],
          [
            {
              start: {idx: 3, key: 'A'},
              end: {idx: 10, key: 'K'}, // K does not exist in KEYS
              value: [AssetPartitionStatus.MATERIALIZED],
            },
          ],
        ]),
      ).toEqual([
        {
          start: {idx: 0, key: 'A'},
          end: {idx: 2, key: 'C'},
          value: ['MATERIALIZED', 'MISSING'],
        },
        {
          start: {idx: 3, key: 'D'},
          end: {idx: 4, key: 'E'},
          value: ['MATERIALIZED'],
        },
        {
          start: {idx: 5, key: 'F'},
          end: {idx: 5, key: 'F'},
          value: ['MATERIALIZED', 'MISSING'],
        },
        {
          start: {idx: 6, key: 'G'},
          end: {idx: 7, key: 'H'},
          value: ['MATERIALIZED'],
        },
        {
          start: {idx: 8, key: 'I'},
          end: {idx: 8, key: 'I'},
          value: ['MATERIALIZED', 'MISSING'],
        },
      ]);
    });

    it('makes no modifications to a single range set', () => {
      expect(mergedRanges(KEYS, [[A_I_Partial]])).toEqual([A_I_Partial]);
      expect(mergedRanges(KEYS, [[A_I]])).toEqual([A_I]);
      expect(mergedRanges(KEYS, [[B_E, G_I]])).toEqual([B_E, G_I]);
    });

    it('merges range sets which overlap', () => {
      expect(mergedRanges(KEYS, [[A_I], [B_E]])).toEqual([
        {
          start: {idx: 0, key: 'A'},
          end: {idx: 0, key: 'A'},
          value: [AssetPartitionStatus.MATERIALIZED, AssetPartitionStatus.MISSING],
        },
        {
          start: {idx: 1, key: 'B'},
          end: {idx: 4, key: 'E'},
          value: [AssetPartitionStatus.MATERIALIZED],
        },
        {
          start: {idx: 5, key: 'F'},
          end: {idx: 8, key: 'I'},
          value: [AssetPartitionStatus.MATERIALIZED, AssetPartitionStatus.MISSING],
        },
      ]);
    });

    it('merges range sets with a one-partition "hole"', () => {
      expect(mergedRanges(KEYS, [[A_I], [B_E, G_I]])).toEqual([
        {
          start: {idx: 0, key: 'A'},
          end: {idx: 0, key: 'A'},
          value: [AssetPartitionStatus.MATERIALIZED, AssetPartitionStatus.MISSING],
        },
        {
          start: {idx: 1, key: 'B'},
          end: {idx: 4, key: 'E'},
          value: [AssetPartitionStatus.MATERIALIZED],
        },
        {
          start: {idx: 5, key: 'F'},
          end: {idx: 5, key: 'F'},
          value: [AssetPartitionStatus.MATERIALIZED, AssetPartitionStatus.MISSING],
        },
        {
          start: {idx: 6, key: 'G'},
          end: {idx: 8, key: 'I'},
          value: [AssetPartitionStatus.MATERIALIZED],
        },
      ]);
    });

    it('should not modify the input data', () => {
      const rangeSets = [[A_I], [B_E, G_I]];
      const before = JSON.stringify({KEYS, rangeSets});
      mergedRanges(KEYS, rangeSets);
      expect(JSON.stringify({KEYS, rangeSets})).toEqual(before);
    });
  });
});
