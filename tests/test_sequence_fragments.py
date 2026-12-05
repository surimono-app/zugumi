"""The sequence evidence comparator must reject meaning, font and fixed-layout losses."""
from copy import deepcopy
import unittest
from inspect_sequence_fragments import inspect_pair


def record():
    return dict(sourcePreserved=True,text='担当甲担当乙条件確認完了',messages=[dict(from_=0,to=1,dash='none')],actors=2,fragments=[dict(label='alt',captions='[条件]',sections=0)],activations=['activation0'],actorNames=[dict(id='A',name='担当甲'),dict(id='B',name='担当乙')],fits=True,native=dict(outsideLabels=0,overfullLabels=0,overlappingLabels=0,considered=1),minPaintPt=9,geometry=[['line','1','2','3','4']])


class SequenceEvidenceTest(unittest.TestCase):
    def test_equal_case_is_accepted(self):
        row=record();inspect_pair(row,deepcopy(row),'equal',fixed=True)

    def test_changed_message_endpoint_is_rejected(self):
        a=record();b=deepcopy(a);b['messages'][0]['to']=0
        with self.assertRaisesRegex(AssertionError,'messages'):inspect_pair(a,b,'edge')

    def test_lost_fragment_or_activation_is_rejected(self):
        for field in ('fragments','activations','actorNames'):
            a=record();b=deepcopy(a);b[field]=[]
            with self.subTest(field=field),self.assertRaises(AssertionError):inspect_pair(a,b,'structure')

    def test_source_or_paper_loss_is_rejected(self):
        for field in ('sourcePreserved','fits'):
            a=record();b=deepcopy(a);b[field]=False
            with self.subTest(field=field),self.assertRaises(AssertionError):inspect_pair(a,b,'contract')

    def test_too_small_paint_and_new_overlap_are_rejected(self):
        a=record();b=deepcopy(a);b['minPaintPt']=7.99
        with self.assertRaisesRegex(AssertionError,'font-floor'):inspect_pair(a,b,'small')
        b=deepcopy(a);b['native']['overlappingLabels']=1
        with self.assertRaisesRegex(AssertionError,'overlappingLabels'):inspect_pair(a,b,'overlap')

    def test_fixed_geometry_changes_and_extra_search_are_rejected(self):
        a=record();b=deepcopy(a);b['geometry'][0][-1]='5'
        with self.assertRaisesRegex(AssertionError,'fixed-geometry'):inspect_pair(a,b,'fixed',fixed=True)
        b=deepcopy(a);b['native']['considered']=5
        with self.assertRaisesRegex(AssertionError,'candidate-budget'):inspect_pair(a,b,'search')


if __name__=='__main__':unittest.main()
