from __future__ import print_function

"""Statistics regressions runnable with stock Python 2.7, without PySpark.

The legacy model reproduces the documented Spark 1.3 shared-zero pipeline.
Production startup separately runs the same hand-calculated fixtures on the
actual Spark context before any real unit output is created.
"""

import copy
import unittest

import spark_write as writer


class PartitionRDD(object):
    """Only partition boundaries and collection are modeled, not Spark APIs."""
    def __init__(self, partitions, audit=None):
        self.partitions = partitions
        self.audit = [] if audit is None else audit

    def getNumPartitions(self):
        return len(self.partitions)

    def mapPartitions(self, function):
        return PartitionRDD([list(function(iter(partition)))
                             for partition in self.partitions], self.audit)

    def collect(self):
        values = [value for partition in self.partitions for value in partition]
        self.audit.append(copy.deepcopy(values))
        # The production boundary serializes summaries back to the driver.
        return copy.deepcopy(values)


class PartitionContext(object):
    def parallelize(self, rows, partitions):
        return PartitionRDD([list(rows[len(rows) * index // partitions:
                                       len(rows) * (index + 1) // partitions])
                             for index in range(partitions)])


def legacy_mutable_aggregate(partitions, table):
    """Model v1's aggregate -> mapPartitions -> fold shared mutable zero.

    Each worker gets a serialized zero object, but seqOp and the subsequent
    per-partition fold refer to that SAME worker object. Driver summaries are
    independently deserialized. See Apache SPARK-6551 / SPARK-9021.
    """
    seq_op = writer.year_stat_add(table)
    summaries = []
    for partition in partitions:
        worker_zero = writer.fresh_stats()
        partial = worker_zero
        for row in partition:
            partial = seq_op(partial, row)
        folded = writer.stat_merge(partial, worker_zero)
        summaries.append(copy.deepcopy(folded))
    result = writer.fresh_stats()
    for summary in summaries:
        writer.stat_merge(result, summary)
    return result


def doubled_statistics(expected):
    result = copy.deepcopy(expected)
    for index in (0, 3, 4):
        result[index] *= 2
    for index in (5, 6):
        result[index] = dict((key, value * 2) for key, value in result[index].items())
    return result


class StatisticsRegressionTests(unittest.TestCase):
    def setUp(self):
        self.context = PartitionContext()
        self.fixtures = writer.stats_test_fixtures()

    def test_fresh_state_has_independent_nested_maps(self):
        left, right = writer.fresh_stats(), writer.fresh_stats()
        self.assertIsNot(left, right)
        self.assertIsNot(left[5], right[5])
        self.assertIsNot(left[6], right[6])
        left[5]["1"] = 9
        self.assertEqual(right, [0, None, None, 0, 0, {}, {}])

    def test_legacy_v1_doubles_all_additive_fields(self):
        rows, expected = self.fixtures["posts"]
        observed = legacy_mutable_aggregate([rows], "posts")
        self.assertEqual(observed, doubled_statistics(expected))
        self.assertEqual(observed[0], 8)
        self.assertEqual(observed[1:3], expected[1:3])
        self.assertNotEqual(observed, expected)

    def test_legacy_v1_bug_with_three_tables_and_empty_partitions(self):
        for table, (rows, expected) in self.fixtures.items():
            partitions = self.context.parallelize(rows, 5).partitions
            self.assertTrue(any(not part for part in partitions))
            self.assertEqual(legacy_mutable_aggregate(partitions, table),
                             doubled_statistics(expected))

    def test_corrected_all_seven_fields_for_each_partitioning(self):
        for table, (rows, expected) in self.fixtures.items():
            for partitions in (1, 2, 5, 9):
                observed = writer.compute_year_stats(self.context.parallelize(rows, partitions), table)
                self.assertEqual(observed, expected, (table, partitions))

    def test_empty_input_and_zero_partitions(self):
        for table in self.fixtures:
            for partitions in ([], [[]], [[], [], []]):
                self.assertEqual(writer.compute_year_stats(PartitionRDD(partitions), table),
                                 [0, None, None, 0, 0, {}, {}])

    def test_explicit_empty_partitions_do_not_duplicate_state(self):
        rows, expected = self.fixtures["posts"]
        rdd = PartitionRDD([[], rows[:1], [], rows[1:], [], []])
        self.assertEqual(writer.compute_year_stats(rdd, "posts"), expected)

    def test_partition_function_allocates_state_per_invocation(self):
        rows, expected = self.fixtures["posts"]
        summarize = writer.year_partition_stats("posts")
        first = list(summarize(iter(rows)))[0]
        second = list(summarize(iter(rows)))[0]
        self.assertEqual(first, expected)
        self.assertEqual(second, expected)
        self.assertIsNot(first, second)
        self.assertIsNot(first[5], second[5])
        self.assertIsNot(first[6], second[6])

    def test_driver_merge_does_not_mutate_its_right_input(self):
        _, expected = self.fixtures["posts"]
        summary = copy.deepcopy(expected)
        original = copy.deepcopy(summary)
        result = writer.stat_merge(writer.fresh_stats(), summary)
        self.assertEqual(result, expected)
        self.assertEqual(summary, original)
        self.assertIsNot(result[5], summary[5])
        self.assertIsNot(result[6], summary[6])

    def test_signed_64_bit_ids_and_exact_negative_sum(self):
        rows = [(writer.integer64(-9223372036854775808), writer.integer64(1704067200), 1),
                (writer.integer64(9223372036854775807), writer.integer64(1704067201), 1)]
        expected = [2, 1704067200, 1704067201, -1, 0, {}, {"1": 2}]
        self.assertEqual(writer.compute_year_stats(self.context.parallelize(rows, 5), "users"), expected)

    def test_collect_contains_only_one_summary_per_partition(self):
        rows = [(writer.integer64(index), writer.integer64(1704067200), 1) for index in range(1000)]
        source = self.context.parallelize(rows, 8)
        stats = writer.compute_year_stats(source, "users")
        self.assertEqual(stats[0], 1000)
        self.assertEqual(stats[3], 499500)
        self.assertEqual(len(source.audit), 1)
        summaries = source.audit[0]
        self.assertEqual(len(summaries), 8)
        self.assertTrue(all(isinstance(item, list) and len(item) == 7 for item in summaries))
        self.assertEqual(sum(item[0] for item in summaries), 1000)

    def test_partition_bound_rejects_before_any_collection(self):
        class TooManyPartitions(object):
            def getNumPartitions(self):
                return writer.MAX_STATS_PARTITIONS + 1
            def mapPartitions(self, function):
                raise AssertionError("Must reject before mapPartitions or collection")
        with self.assertRaises(RuntimeError):
            writer.compute_year_stats(TooManyPartitions(), "users")

    def test_missing_summary_is_rejected(self):
        class MissingSummary(PartitionRDD):
            def mapPartitions(self, function):
                return PartitionRDD([])
        with self.assertRaises(RuntimeError):
            writer.compute_year_stats(MissingSummary([[]]), "users")

    def test_mismatch_diagnostic_contains_year_and_both_values(self):
        item = {"rows": 4, "min_creation_epoch_utc": 1704067200,
                "max_creation_epoch_utc": 1709251200}
        observed = [8, 1704067200, 1709251200, 0, 0, {}, {}]
        try:
            writer.check_annual_stats("2024", item, observed)
        except RuntimeError as error:
            for text in ("year=2024", "expected_rows=4", "observed_rows=8",
                         "expected_epoch_range=[1704067200,1709251200]",
                         "observed_epoch_range=[1704067200,1709251200]"):
                self.assertIn(text, str(error))
        else:
            self.fail("Wrong count must fail")

    def test_runtime_self_test_exercises_nine_fixture_cases(self):
        self.assertEqual(writer.stats_runtime_self_test(self.context), 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
