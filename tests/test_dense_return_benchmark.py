"""A fast-looking sample must still carry all dense connections and warnings."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from benchmark_dense_returns import validate_sample


class DenseReturnSamples(unittest.TestCase):
    def sample(self):
        return {'ok':True,'sourcePreserved':True,'fits':False,
                'svgInventory':{'nodes':1,'edges':500,'groups':0},
                'negativeControls':{'missingNode':True,'missingEdge':True},
                'diagnostics':[{'code':'paper.overflow'}],
                'smallestTextPt':9,'elapsedMs':600,'maxTimerGapMs':610}

    def test_complete_view_with_paper_limit_is_a_valid_performance_sample(self):
        validate_sample(self.sample(),500)

    def test_missing_visible_connection_does_not_count_as_a_faster_sample(self):
        sample=self.sample()
        sample['svgInventory']['edges']=499
        with self.assertRaisesRegex(ValueError,'omitted rendered'):
            validate_sample(sample,500)

    def test_missing_svg_negative_control_must_be_effective(self):
        sample=self.sample()
        sample['negativeControls']['missingEdge']=False
        with self.assertRaisesRegex(ValueError,'missing-element'):
            validate_sample(sample,500)

    def test_speed_cannot_be_obtained_by_hiding_diagnostics_or_shrinking_text(self):
        for changes in ({'diagnostics':[]},{'smallestTextPt':6},{'sourcePreserved':False},{'fits':True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                validate_sample({**self.sample(),**changes},500)

    def test_only_finite_nonnegative_timings_are_accepted(self):
        for key in ('elapsedMs','maxTimerGapMs'):
            for value in (float('nan'),float('inf'),-1):
                sample=copy.deepcopy(self.sample())
                sample[key]=value
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    validate_sample(sample,500)


if __name__=='__main__':
    unittest.main()
