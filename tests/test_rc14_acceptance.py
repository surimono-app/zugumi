"""Paper limits are accepted only with identical baseline bodies and visible text."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verify_rc14 import class_style_signature, validate_author_warning, validate_page, validate_reference_source
from measure_paper_reference import without_orientation


def page():
    return {'ok':True,'fits':True,'sourcePreserved':True,'diagnostics':[],
            'missing':[],'outside':[],'broken':[],'minPt':9,'labels':5,
            'widthPt':100,'heightPt':100,'reportedWidthPt':100,'reportedHeightPt':100}


def overflow():
    item=page();item['fits']=False;item['widthPt']=item['reportedWidthPt']=500
    item['diagnostics']=[{'code':'paper.overflow'}]
    return {'ok':False,'sourcePreserved':True,'diagnostics':[{'code':'paper.overflow'}],
            'overflowInspection':item}


class Rc14AcceptanceTests(unittest.TestCase):
    def test_known_paper_limit_remains_a_failed_proof(self):
        item=overflow()
        self.assertEqual(validate_page(item,'known','A5',allow_overflow=True),'paper-limit')
        self.assertFalse(item['ok'])

    def test_undeclared_paper_limit_is_rejected(self):
        with self.assertRaises(ValueError):validate_page(overflow(),'new','A5')

    def test_allowed_limit_cannot_hide_missing_labels(self):
        item=overflow();item['overflowInspection']['missing']=['必要な契約']
        with self.assertRaisesRegex(ValueError,'missing'):
            validate_page(item,'known','A5',allow_overflow=True)

    def test_allowed_limit_cannot_hide_small_text(self):
        item=overflow();item['overflowInspection']['minPt']=7.1
        with self.assertRaisesRegex(ValueError,'font'):
            validate_page(item,'known','A5',allow_overflow=True)

    def test_success_must_be_inside_actual_paper(self):
        item=page();item['widthPt']=item['reportedWidthPt']=500
        with self.assertRaisesRegex(ValueError,'width'):
            validate_page(item,'false-fit','A5',allow_overflow=True)

    def test_more_candidates_require_explicit_permission(self):
        item=page();item['profile']={'considered':4,'overlappingLabels':0,'outsideLabels':0,'overfullLabels':0}
        with self.assertRaisesRegex(ValueError,'candidate'):
            validate_page(item,'preserve','A5')
        self.assertEqual(validate_page(item,'auto','A5',candidate_budget=4),'printed')

    def test_diagnostic_code_is_specific(self):
        item={'ok':False,'sourcePreserved':True,'diagnostics':[{'code':'native-orientation-unsupported'}]}
        self.assertEqual(validate_page(item,'sequence','A5',('native-orientation-unsupported',)),'diagnosed')
        with self.assertRaises(ValueError):validate_page(item,'sequence','A5',('paper.overflow',))

    def test_reference_preserves_mermaid_body_and_direction(self):
        source='classDiagram\n  %% zugumi: orientation=auto\n direction RL\n A --> B\n'
        reference=without_orientation(source)
        row={'sourceSHA256':sha256(source.encode()).hexdigest(),
             'referenceSourceSHA256':sha256(reference.encode()).hexdigest(),
             'transformation':'remove-new-orientation-comment'}
        validate_reference_source(row,source,reference,'sample')
        for changed in (reference.replace('RL','TB'),reference.replace('A --> B','B --> A')):
            altered={**row,'referenceSourceSHA256':sha256(changed.encode()).hexdigest()}
            with self.assertRaisesRegex(ValueError,'equivalent Mermaid body'):
                validate_reference_source(altered,source,changed,'sample')

    def test_author_warning_is_explicit_and_not_counted_as_clean(self):
        item=page();item['shapes']=4
        item['diagnostics']=[{'code':'native-label-geometry','path':'nativeLayout','message':'重なり1件'}]
        item['profile']={'overlappingLabels':1,'outsideLabels':0,'overfullLabels':0,'considered':3}
        baseline=deepcopy(item)
        self.assertEqual(validate_author_warning(item,baseline,'author','A5'),'author-warning')
        with self.assertRaises(ValueError): validate_page(item,'author','A5')
        item['profile']['overlappingLabels']=2
        with self.assertRaisesRegex(ValueError,'overlap'):
            validate_author_warning(item,baseline,'author','A5')

    def test_author_warning_cannot_accept_a_new_warning(self):
        before=page();before['shapes']=4;before['profile']={'overlappingLabels':0,'outsideLabels':0,'overfullLabels':0,'considered':3}
        after=deepcopy(before);after['diagnostics']=[{'code':'native-label-geometry'}];after['profile']['overlappingLabels']=1
        with self.assertRaisesRegex(ValueError,'same authored-position warning'):
            validate_author_warning(after,before,'new','A5')

    def test_modifier_repair_is_limited_to_declared_owner_and_member(self):
        run={'text':'load','italic':'normal','weight':'700','decoration':'none'}
        row={'styles':[{'owner':name,'text':'load','runs':[run]} for name in ('Repository','Adapter')],
             'declaredModifiers':[{'owner':'Repository','text':'load','italic':True,'underline':False}]}
        signature=class_style_signature(row,True)
        by_owner={item[0]:item[2] for item in signature}
        self.assertTrue(all(char[1]=='italic' and char[2]=='700' for char in by_owner['Repository']))
        self.assertTrue(all(char[1]=='normal' and char[2]=='700' for char in by_owner['Adapter']))

    def test_static_modifier_preserves_existing_decoration(self):
        row={'styles':[{'owner':'Service','text':'save','runs':[{'text':'save','italic':'normal','weight':'400','decoration':'line-through'}]}],
             'declaredModifiers':[{'owner':'Service','text':'save','italic':False,'underline':True}]}
        self.assertEqual({char[3] for char in class_style_signature(row,True)[0][2]}, {'line-through underline'})

    def test_reference_hash_cannot_reuse_another_manuscript(self):
        source='stateDiagram-v2\n [*] --> Ready\n'
        row={'sourceSHA256':'0'*64,'referenceSourceSHA256':sha256(source.encode()).hexdigest(),'transformation':'unchanged'}
        with self.assertRaisesRegex(ValueError,'authored source'):
            validate_reference_source(row,source,source,'sample')


if __name__=='__main__':unittest.main()
