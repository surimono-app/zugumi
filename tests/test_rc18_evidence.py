"""Reject stale RC18 receipts, changed semantic cells and hidden candidate failures."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from verify_rc18 import (RC17_CORE_SHA256,receipt,candidate_budget,validate_trials,
    validate_er_pair,validate_c4_pair,validate_declared_page,validate_saved_native_bytes)


def trial_row():
    native={'considered':1,'layoutScale':1,'smallestTextPt':9,
        'trials':[{'strategy':'standard','rendered':True,'selected':True,'widthPt':100,'heightPt':90,
            'fitsAtPlannedScale':True,'fitSmallestTextPt':9,'outsideLabels':0,'overfullLabels':0,'overlappingLabels':0}]}
    return native,{'after':{'widthPt':100,'heightPt':90}}


def er():
    return {'ok':True,'sourcePreserved':True,'fits':True,'text':['A','B','id'],
        'edges':[{'id':'A-B','start':'one','end':'many','dash':'0px'}],
        'routes':{'endpoints':[{'id':'A-B','nodes':['A','B']}],'crossingPairs':[],'nodeTraversals':[]},
        'native':{'considered':3,'smallestTextPt':9,'outsideLabels':0,'overfullLabels':0,
            'overlappingLabels':0,'sourceDirection':'LR','selectedDirection':'LR'},
        'tables':[{'name':'A','reflow':True,'colors':['black'],
            'cells':[{'kind':'attribute-name','text':'originalId','fontPt':9,'outside':False,'columnCrossing':False}]}]}


def c4():
    return {'ok':True,'sourcePreserved':True,'fits':True,'text':['a','b'],'shapes':2,'markers':['M1,1'],
        'groups':[{'start':[0,0],'end':[10,10],'owners':[0,1],'captions':[
            {'text':'label','lines':['label'],'geometry':[1,2,3,4],'contacts':0}]}],
        'native':{'considered':3,'smallestTextPt':9}}


class Rc18EvidenceTests(unittest.TestCase):
    def test_receipt_rejects_wrong_core_reference_and_network(self):
        record={'coreSHA256':'a'*64,'beforeSHA256':RC17_CORE_SHA256,'externalRequests':[],'pageErrors':[]}
        with patch('verify_rc18.read',return_value=record):
            self.assertIs(receipt('case','a'*64,baseline=True),record)
            for field,value,message in [('coreSHA256','b'*64,'stale core'),
                    ('beforeSHA256','c'*64,'RC17 reference'),('externalRequests',['https://bad.invalid'],'runtime/network')]:
                old=record[field];record[field]=value
                with self.subTest(field=field),self.assertRaisesRegex(ValueError,message):receipt('case','a'*64,baseline=True)
                record[field]=old

    def test_family_candidate_budgets_are_bounded(self):
        for kind in ('stateDiagram-v2','erDiagram','sequenceDiagram'):
            self.assertEqual(candidate_budget(kind,kind),4)
        self.assertEqual(candidate_budget('C4Context','C4Context'),3)
        self.assertEqual(candidate_budget('stateDiagram-v2','%% zugumi: orientation=auto\nstateDiagram-v2'),5)
        self.assertEqual(candidate_budget('classDiagram','%% zugumi: orientation=auto\nclassDiagram'),4)

    def test_trial_result_binds_selected_dimensions_and_single_choice(self):
        native,placement=trial_row();validate_trials(native,placement,'trial',4)
        for mutate in (lambda r:r.update(considered=2),lambda r:r['trials'][0].update(selected=False),
                lambda r:r['trials'][0].update(rendered=False),lambda r:r['trials'][0].update(widthPt=99),
                lambda r:r['trials'][0].update(fitSmallestTextPt=float('nan'))):
            n=deepcopy(native);mutate(n)
            with self.assertRaises(ValueError):validate_trials(n,placement,'trial',4)

    def test_failed_and_unmeasured_candidates_are_not_fabricated(self):
        native,placement=trial_row();native['considered']=2
        native['trials'].append({'strategy':'state-layout','selected':False,'rendered':False})
        native['trials'][0]['overlappingLabels']=None
        validate_trials(native,placement,'trial',4)
        native['trials'][1]['widthPt']=0
        with self.assertRaises(ValueError):validate_trials(native,placement,'trial',4)

    def test_fixed_candidate_cannot_use_alternate_strategy(self):
        native,placement=trial_row();validate_trials(native,placement,'fixed',1,fixed=True)
        native['trials'][0]['strategy']='state-layout'
        with self.assertRaises(ValueError):validate_trials(native,placement,'fixed',1,fixed=True)

    def test_er_cell_meaning_font_and_each_boundary_are_preserved(self):
        before=er();validate_er_pair(before,deepcopy(before),'ER')
        for field,value in [('text','changed'),('kind','attribute-type'),('fontPt',7.9),
                ('outside',True),('columnCrossing',True)]:
            after=deepcopy(before);after['tables'][0]['cells'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_er_pair(before,after,'ER')

    def test_er_edge_owner_direction_markers_and_color_cannot_change(self):
        before=er()
        for mutate in (lambda r:r['routes']['endpoints'][0].update(nodes=['B','A']),
                lambda r:r['edges'][0].update(end='one'),lambda r:r['tables'][0].update(colors=['red']),
                lambda r:r['native'].update(selectedDirection='TB'),lambda r:r['native'].update(considered=5),
                lambda r:r['routes']['nodeTraversals'].append('through unrelated table')):
            after=deepcopy(before);mutate(after)
            with self.assertRaises(ValueError):validate_er_pair(before,after,'ER')

    def test_c4_locked_position_and_unlocked_collision_are_independent(self):
        before=c4();validate_c4_pair(before,deepcopy(before),[0],'A4','C4')
        moved=deepcopy(before);moved['groups'][0]['captions'][0]['geometry'][0]=2
        with self.assertRaises(ValueError):validate_c4_pair(before,moved,[0],'A4','C4')
        validate_c4_pair(before,moved,[],'A4','C4')
        moved['groups'][0]['captions'][0]['contacts']=1
        with self.assertRaises(ValueError):validate_c4_pair(before,moved,[],'A4','C4')

    def test_c4_fixed_cannot_move_any_caption_or_endpoint(self):
        before=c4();after=deepcopy(before);after['native']['considered']=1
        validate_c4_pair(before,after,[],'A5','C4',fixed=True)
        after['groups'][0]['end'][1]=11
        with self.assertRaises(ValueError):validate_c4_pair(before,after,[],'A5','C4',fixed=True)

    def test_saved_er_bytes_reject_changed_text_key_marker_dash_and_font(self):
        raw = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="100pt" viewBox="0 0 100 100" font-size="9px"><defs><marker id="many"><path d="M0,0 L4,2 L0,4"/></marker></defs><g class="node"><g class="label name"><text>A</text></g><g class="label attribute-name"><text>originalId</text></g></g><path data-edge="true" data-id="A-A" d="M10,10 L20,20" marker-end="url(#many)" stroke-dasharray="0px"/></svg>'
        row = {'text':['A','originalId'],'dimensions':{'widthPt':100,'heightPt':100},
            'tables':[{'name':'A','reflow':False,'cells':[{'kind':'label name','text':'A'},{'kind':'label attribute-name','text':'originalId'}]}],
            'edges':[{'id':'A-A','start':None,'end':'<path d="M0,0 L4,2 L0,4"/>','dash':'0px'}]}
        validate_saved_native_bytes(raw,row,'saved')
        mutations = [('originalId','changedId'),('label attribute-name','label attribute-type'),
            ('L4,2','L9,2'),('marker-end="url(#many)"','marker-end="none"'),
            ('stroke-dasharray="0px"','stroke-dasharray="5px"'),('font-size="9px"','font-size="5px"'),
            ('<text>A','<text display="none">A'),('width="100pt"','width="99pt"')]
        for old,new in mutations:
            with self.subTest(mutation=old),self.assertRaises(ValueError):
                validate_saved_native_bytes(raw.replace(old,new),row,'saved')

    def test_warning_inventory_rejects_missing_duplicate_or_changed_warning(self):
        spec={'expectedDiagnostics':{},'allowPaperOverflow':[],'expectedWarnings':{'A4':['native-label-geometry']}}
        row={'ok':True,'fits':True,'sourcePreserved':True,'missing':[],'outside':[],'broken':[],
            'labels':4,'minPt':9,'widthPt':100,'heightPt':90,'reportedWidthPt':100,'reportedHeightPt':90,
            'profile':{'considered':3,'outsideLabels':0,'overfullLabels':0,'overlappingLabels':0,
                'c4Geometry':{'complete':True,'captionNodeContacts':1}},
            'diagnostics':[{'code':'native-label-geometry','message':'author caption contacts a node'}]}
        self.assertEqual(validate_declared_page(row,spec,'A4','warning',3),'author-warning')
        for codes in ([],['paper.overflow'],['native-label-geometry','native-label-geometry']):
            changed=deepcopy(row);changed['diagnostics']=[{'code':c} for c in codes]
            with self.assertRaises(ValueError):validate_declared_page(changed,spec,'A4','warning',3)


if __name__=='__main__':unittest.main()
