import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import review
from search import exact_command,ranked

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.src={'test':{'pages':2,'cpus':['S7-1200'],'tia':'V1','s7_1200_fw':'1','s7_1500_fw':'1','g2_fw':'—','url':'https://example.com/manual.pdf'}}
        self.patches=[patch.object(review,'DATA',self.root),patch.object(review,'SOURCES',self.src),patch.object(review,'current_digest',return_value='abc')]
        for p in self.patches:p.start()
        self.state=review.load('test')
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def page(self,n=1):return review.update_page(self.state,'test',n,[{'kind':'instruction','description':'Synthetic test row','S7-1200':'✓','SCL':'TEST_CMD'}],'Instruction / data tables','Synthetic, no footnotes')
    def test_requires_all_passes_and_pages(self):
        self.page();review.save('test',self.state)
        with self.assertRaises(ValueError):review.publish_all()
        with self.assertRaises(ValueError):review.approve(self.state,'test',1,2,'A')
        for p in (1,2):
            self.page(p)
            for n in (1,2,3):review.approve(self.state,'test',p,n,'Tester')
        review.save('test',self.state);self.assertEqual(review.coverage('test'),([1,2],2));review.publish_all();self.assertTrue(review.publication_valid())
        self.state['pages']['1']['rows'][0]['description']='changed';review.save('test',self.state);self.assertFalse(review.publication_valid())
    def test_change_resets_approvals(self):
        p=self.page();review.approve(self.state,'test',1,1,'A');self.assertEqual(len(review.checks(p)),1)
        r=p['rows'][0].copy();r['description']='corrected'
        p=review.update_page(self.state,'test',1,[r],p['classification'],p['notes']);self.assertEqual(review.checks(p),[])
    def test_invalid_marker_and_version_claim(self):
        p=self.page();p['rows'][0]['S7-1200']='?';p['rows'][0]['introduced_tia']='V1'
        self.assertGreaterEqual(len(review.validate_page('test',p)),2)
        with self.assertRaises(ValueError):review.approve(self.state,'test',1,1,'A')
    def test_source_change_invalidates(self):
        self.page();review.save('test',self.state)
        with patch.object(review,'current_digest',return_value='new'):self.assertEqual(review.load('test')['pages'],{})

    def test_ignored_page_counts_as_covered(self):
        review.update_page(self.state,'test',1,[],'No relevant tables','No table')
        review.set_ignored(self.state,'test',[1],'No instruction table')
        self.assertEqual(review.validate_page('test',self.state['pages']['1']),[])
        self.assertEqual(review.coverage('test',self.state),([1],2))
        with self.assertRaises(ValueError):review.approve(self.state,'test',1,1,'A')

    def test_question_equals_is_a_valid_language_mnemonic(self):
        p=self.page();p['rows'][0]['LAD']='';p['rows'][0]['SCL']='?='
        self.assertEqual(review.validate_page('test',p),[])

    def test_page_with_rows_cannot_be_ignored(self):
        self.page()
        with self.assertRaises(ValueError):review.set_ignored(self.state,'test',[1],'x')

    def test_publish_single_edition(self):
        for p in (1,2):
            self.page(p)
            for n in (1,2,3):review.approve(self.state,'test',p,n,'Tester')
        review.save('test',self.state)
        review.publish_edition('test')
        self.assertTrue(review.edition_publication_valid('test'))
        review.invalidate_publication('test')
        self.assertFalse(review.edition_publication_valid('test'))

    def test_ignored_page_publishes_without_three_passes(self):
        review.update_page(self.state,'test',1,[],'No relevant tables','No table')
        review.set_ignored(self.state,'test',[1],'No table')
        self.page(2)
        for n in (1,2,3):review.approve(self.state,'test',2,n,'Tester')
        review.save('test',self.state)
        review.publish_all()
        self.assertTrue(review.publication_valid())

class SearchTests(unittest.TestCase):
    def test_search(self):
        rows=[{'SCL':'Program_Alarm','description':'Generate program alarm','notes':'Firmware restriction'},{'SCL':'TON','description':'On delay timer','notes':'Pneumatic'}]
        self.assertTrue(exact_command(rows[0],'program_alarm'));self.assertFalse(exact_command(rows[0],'alarm'))
        self.assertEqual(ranked(rows,'progam_alarm')[0][1],rows[0]);self.assertEqual(ranked(rows,'firmware restriction')[0][1],rows[0]);self.assertEqual(ranked(rows,'on delay')[0][1],rows[1])

if __name__=='__main__':unittest.main()
