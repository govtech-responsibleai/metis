"""Semantic output must use bound embeddings, never lexical scores as coverage."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.criteria_workbench.core import digest
from src.criteria_workbench.__main__ import write, projection
from src.criteria_workbench.semantic import semantic_build, REVISION


class SemanticPipelineTests(unittest.TestCase):
    def test_cached_embeddings_work_offline_without_model_loading(self):
        docs = [{'text':'privacy', 'id':'v8:c1'}, {'text':'private data', 'id':'requirement:r1'}]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write(folder/'embeddings'/'core.json', {'documents_hash':digest(docs),
                  'model':{'revision':REVISION}, 'vectors':[[1,0],[0,1]]})
            with patch('src.criteria_workbench.__main__.state', return_value=(folder,{'items':[]},[],[],[])), patch('src.criteria_workbench.semantic.documents',return_value=docs), patch('src.criteria_workbench.__main__.build') as build:
                semantic_build(folder,offline=True)
                build.assert_called_once_with(folder,folder/'embeddings'/'core.json',algorithm='umap')

    def test_invalid_cache_fails_closed(self):
        docs = [{'text':'privacy', 'id':'v8:c1'}]
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            write(folder/'embeddings'/'core.json',{'documents_hash':digest(docs),'model':{'revision':REVISION},'vectors':[[0,0]]})
            with patch('src.criteria_workbench.__main__.state', return_value=(folder,{'items':[]},[],[],[])), patch('src.criteria_workbench.semantic.documents',return_value=docs), self.assertRaisesRegex(ValueError,'Zero vector'):
                semantic_build(folder,offline=True)

    def test_identical_text_positions_shared_in_pca(self):
        try:
            import numpy
        except ImportError:
            self.skipTest('Optional numpy missing')
        vectors=[[1,0,0],[1,0,0],[0,1,0],[0,0,1]]
        out=projection(vectors,[{'id':str(i)} for i in range(4)],'pca')
        self.assertEqual(out['points'][0]['x'],out['points'][1]['x'])
        self.assertEqual(out['points'][0]['y'],out['points'][1]['y'])
