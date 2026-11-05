"""Citation numbering, persistence, export and IPC regression tests."""
from pathlib import Path
import struct
import tempfile
import unittest
from citations import resolve, pack, unpack, CitationError
from citation_gui import Row, Snapshot, make_updates, encode_updates, read_snapshot, import_entries
from exo_to_pptx import convert, ConversionError
from test_converter import HEADER, text_object
from pptx import Presentation

ENTRIES = {'smith2024': 'Smith et al., First paper, 2024.', 'tanaka2025': '田中ほか, 第二の論文, 2025.'}

class CitationTests(unittest.TestCase):
    def test_restore_all_cites_after_inline_formatting_and_line_break_edits(self):
        from citation_state import recover, update_state
        templates = {0:r'Alpha\cite{smith2024} beta\cite{tanaka2025} again\cite{smith2024}',
                     1:r'Other\cite{tanaka2025}'}
        rows = [(i,i*30,0,t) for i,t in templates.items()]
        rendered = resolve(rows, ENTRIES)[0]
        state = update_state({'version':1,'scenes':{}},0,rows,templates,rendered,ENTRIES)
        changed = [(10,60,1,'<s,,B>Alpha<s>[1]\n beta<#ff0000>[2]<#> again[1]'),
                   (11,30,0,'Other[2]')]
        recovered, catalog, _ = recover(changed,state)
        self.assertEqual(recovered[10], r'<s,,B>Alpha<s>\cite{smith2024}'+'\n'+
                         r' beta<#ff0000>\cite{tanaka2025}<#> again\cite{smith2024}')
        self.assertEqual(recovered[11], templates[1])
        snap = Snapshot((1,2,3,4),0,[Row(i,0,s,89,l,-1,t) for i,s,l,t in changed])
        self.assertEqual(len(make_updates(snap,recovered,catalog,restore=True)[0]),2)

    def test_restore_retains_numbered_history_and_preserves_updated_width(self):
        from citation_state import recover, recover_widths, update_state
        templates = {0:r'Alpha\cite{smith2024}',1:r'\ref{smith2024}'}
        rows = [(i,0,i,t) for i,t in templates.items()]
        rendered = resolve(rows,ENTRIES)[0]
        state = update_state({'version':1,'scenes':{}},0,rows,templates,rendered,ENTRIES,{1:180})
        restored = update_state(state,0,rows,templates,templates,ENTRIES,{1:300})
        changed = [(10,0,0,'<s,,B>Alpha<s>[1]'),(1,0,1,templates[1])]
        recovered, _, _ = recover(changed,restored)
        self.assertEqual(recovered[10],r'<s,,B>Alpha<s>\cite{smith2024}')
        self.assertEqual(recover_widths(changed,restored,0,recovered)[1],300)
        self.assertTrue(restored['scenes']['0']['history'])

    def test_cites_keep_keys_when_unrelated_wording_is_added(self):
        from citation_state import recover, update_state
        templates = {0:r'First finding\cite{smith2024}; second finding\cite{tanaka2025}.'}
        rows = [(0,0,0,templates[0])]
        rendered = resolve(rows,ENTRIES)[0]
        state = update_state({'version':1,'scenes':{}},0,rows,templates,rendered,ENTRIES)
        changed = 'New heading\n'+rendered[0]+'\nAdditional explanation'
        recovered = recover([(0,0,0,changed)],state)[0]
        self.assertEqual(recovered[0], 'New heading\n'+templates[0]+'\nAdditional explanation')

    def test_lost_cites_are_recovered_from_export_bibliography_without_changing_files(self):
        import json
        from citation_state import recover
        from citation_recovery import supplement_state
        text = 'Alpha[1] beta[2] again[1]'
        entries = {'a':'Author A, paper A.', 'b':'Author B, paper B.'}
        state = {'version':1,'scenes':{'0':{'entries':entries,'rows':[
            {'index':2,'start':0,'layer':2,'template':r'\ref{a}\ref{b}',
             'rendered':r'\ref{a}\ref{b}','max_width':300}]}}}
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder); source = base/'demo3.exo'
            source.write_text(HEADER+text_object(text)+text_object('[1] '+entries['a']+'\n'+
                         '[2] '+entries['b'],ident=1,layer=3),encoding='utf8')
            before = source.read_bytes()
            rows = [(20,30,1,'<s,,B>Alpha<s>[1]\n beta[2] again[1]')]
            augmented = supplement_state(rows,state,0,base/'demo.references.json',entries)
            result = recover(rows,augmented,0)[0]
            self.assertEqual(result[20],r'<s,,B>Alpha<s>\cite{a}'+'\n'+r' beta\cite{b} again\cite{a}')
            self.assertEqual(source.read_bytes(),before)
            self.assertNotIn('history',state['scenes']['0'])

    def test_remaining_bibliography_key_is_inferred_only_when_unique(self):
        from citation_recovery import evidence_records
        entries = {'a':'Paper A.','b':'Paper B.','c':'Paper C.'}
        records = evidence_records([['Alpha[5] beta[6]','[6] Paper B.',r'\ref{a}\ref{b}']],entries)
        self.assertEqual(records[0]['template'],r'Alpha\cite{a} beta\cite{b}')
        records = evidence_records([['Alpha[5] beta[6]','[6] Paper B.',r'\ref{a}\ref{b}\ref{c}']],entries)
        self.assertEqual(records[0]['template'],r'Alpha[5] beta\cite{b}')

    def test_footnote_wrapping_preserves_controls_and_uses_styled_widths(self):
        from citation_wrap import wrap_footnotes
        from text_controls import Style, paragraphs, measure_runs
        from exo_to_pptx import measure_text
        text = '[1] <s,,B>Long author name<s>, <s36>Big title<s>, <#ff0000>2026<#>.'
        styles = {0:({'font':'MS Gothic','サイズ':'24','spacing_x':'2'}, {'拡大率':'150'})}
        wrapped = wrap_footnotes({0:text}, {0:r'\ref{a}'}, {0:200}, styles)[0]
        self.assertIn('\n', wrapped)
        self.assertEqual(wrapped.replace('\n',''), text)
        for line in paragraphs(wrapped, Style('MS Gothic',24)):
            self.assertLessEqual(measure_runs(line, measure_text, 2)[0]*1.5,200)

    def test_wrap_keeps_words_and_paragraphs_and_splits_long_tokens(self):
        from citation_wrap import wrap_text, validate_width
        text = 'Alpha beta gamma\n日本語の長い脚注\n\nhttps://long.example/path'
        wrapped = wrap_text(text, 7, len)
        self.assertTrue(all(len(line) <= 7 for line in wrapped.split('\n')))
        self.assertEqual(wrapped.replace('\n',''), text.replace('\n',''))
        self.assertIn('Alpha \n', wrapped)
        self.assertIn('\n\n', wrapped)
        with self.assertRaises(CitationError): wrap_text('漢', 1, lambda t: 20*len(t))
        for width in ('NaN', '-1', 'bad'):
            with self.assertRaises(CitationError): validate_width(width)

    def test_max_width_survives_update_restore_reordering_and_pptx(self):
        from citation_state import recover, recover_widths, update_state, save_state
        from citation_wrap import wrap_footnotes
        from exo_to_pptx import measure_text
        entries = {'a': '著者A, A long paper title with several words, 2024.', 'b': '著者B, Second paper, 2025.'}
        templates = {0:r'本文\cite{a}', 1:r'\ref{a}'}
        rows = [(0,0,0,templates[0]), (1,0,1,templates[1])]
        snapshot = Snapshot((1,2,3,4),0,[Row(i,0,s,89,l,-1,t) for i,s,l,t in rows])
        widths = {1:180}
        styles = {1:({'font':'MS Gothic','サイズ':'24','spacing_x':'2'}, {'拡大率':'150'})}
        _, rendered, _ = make_updates(snapshot, templates, entries, widths=widths, styles=styles)
        self.assertIn('\n', rendered[1])
        for line in rendered[1].splitlines():
            self.assertLessEqual((measure_text((line,), 'MS Gothic',24)[0][0]+max(0,len(line)-1)*2)*1.5,180)
        state = update_state({'version':1,'scenes':{}},0,rows,templates,rendered,entries,widths)
        moved = [(10,30,0,rendered[0]), (11,30,1,rendered[1]), (12,0,0,r'New\cite{b}')]
        recovered, catalog, _ = recover(moved,state)
        loaded_widths = recover_widths(moved,state,0,recovered)
        self.assertEqual(loaded_widths[11],180)
        new_snapshot = Snapshot((1,2,3,4),0,[Row(i,0,s,89,l,-1,t) for i,s,l,t in moved])
        _, rewrapped, _ = make_updates(new_snapshot,recovered,catalog,widths=loaded_widths,styles={11:styles[1]})
        self.assertTrue(rewrapped[11].startswith('[2]'))
        self.assertIn('\n',rewrapped[11])
        restored = make_updates(new_snapshot,recovered,catalog,restore=True,widths=loaded_widths)[0]
        self.assertIn((11,0,r'\ref{a}'),restored)
        # The same saved width is used when PPTX conversion regenerates text.
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); src = base/'scene.exo'; output = base/'wrapped.pptx'
            metadata = base/'scene.citations.json'; save_state(metadata,state)
            src.write_text(HEADER+text_object(rendered[0],ident=0)+text_object(rendered[1],ident=1,layer=3)
                           .replace('サイズ=48','サイズ=24').replace('spacing_x=0','spacing_x=2')
                           .replace('拡大率=100.00','拡大率=150.00'),encoding='utf-8')
            convert(src,output,frames=[1],citation_state=metadata)
            strings = [shape.text for shape in Presentation(output).slides[0].shapes]
            self.assertIn(rendered[1], strings)
        wider = wrap_footnotes(rendered,templates,{1:600},styles)
        self.assertLessEqual(wider[1].count('\n'),rendered[1].count('\n'))

    def test_restore_returns_both_cite_and_wrapped_ref_to_keys(self):
        from citation_state import recover, update_state
        entries = {'paperA':'Author A, Title A, 2024.', 'paperB':'Author B, Title B, 2025.'}
        templates = {0:r'本文\cite{paperA}', 1:r'\ref{paperA}'+'\n'+r'\ref{paperB}'}
        rows = [(i,0,i,t) for i,t in templates.items()]
        rendered = resolve(rows, entries)[0]
        state = update_state({'version':1,'scenes':{}},0,rows,templates,rendered,entries)
        changed = [(10,0,0,rendered[0]), (11,0,1,
                   '[1]Author A,\r\nTitle A, 2024.\r\n[2] Author B, Title\r\n B, 2025.')]
        recovered, catalog, _ = recover(changed,state)
        snapshot = Snapshot((1,2,3,4),0,[Row(i,0,s,59,l,-1,t) for i,s,l,t in changed])
        updates, _, _ = make_updates(snapshot,recovered,catalog,restore=True)
        self.assertEqual(dict((i,t) for i,f,t in updates),
                         {10:r'本文\cite{paperA}', 11:r'\ref{paperA}'+'\n'+r'\ref{paperB}'})
        restored = [(i,s,l,recovered[i]) for i,s,l,t in changed]
        round_trip = recover(restored, update_state(state,0,changed,recovered,recovered,catalog))[0]
        self.assertEqual(round_trip,recovered)

    def test_restore_repairs_orphaned_ref_in_saved_template(self):
        from citation_state import recover
        visible = '本文[1]\n[1] ' + ENTRIES['smith2024']
        state = {'version':1,'scenes':{'0':{'entries':ENTRIES,'rows':[
            {'template':r'本文\cite{smith2024}'+'\n[1] '+ENTRIES['smith2024'], 'rendered':visible}]}}}
        templates, entries, _ = recover([(0,0,0,visible)],state)
        snapshot = Snapshot((1,2,3,4),0,[Row(0,0,0,59,0,-1,visible)])
        self.assertEqual(make_updates(snapshot,templates,entries,restore=True)[0],
                         [(0,0,r'本文\cite{smith2024}'+'\n'+r'\ref{smith2024}')])

    def test_insert_reference_into_converted_footnotes_and_renumber_all(self):
        from citation_state import recover, update_state
        entries = {**ENTRIES, 'new2026': 'New paper, 2026.'}
        templates = {0:r'A\cite{smith2024}', 1:r'B\cite{tanaka2025}',
                     2:r'\ref{smith2024}'+'\n'+r'\ref{tanaka2025}'}
        rows = [(i, i*30, i, t) for i, t in templates.items()]
        rendered = resolve(rows, entries)[0]
        state = update_state({'version':1,'scenes':{}}, 0, rows, templates, rendered, entries)
        changed = [(10,0,0,rendered[0]), (11,15,0,r'New\cite{new2026}'),
                   (12,30,0,rendered[1]),
                   (13,0,3,rendered[2].splitlines()[0]+'\r\n'+r'\ref{new2026}'+'\r\n'+rendered[2].splitlines()[1])]
        recovered, catalog, warnings = recover(changed, state)
        self.assertFalse(warnings)
        result, numbers, _, _ = resolve([(i,s,l,recovered[i]) for i,s,l,t in changed], catalog)
        self.assertEqual(numbers, {'smith2024':1,'new2026':2,'tanaka2025':3})
        self.assertEqual(result[12], 'B[3]')
        self.assertEqual(result[13].splitlines(), ['[1] '+entries['smith2024'],
                         '[2] '+entries['new2026'], '[3] '+entries['tanaka2025']])
        snapshot = Snapshot((1,2,3,4),0,[Row(i,0,s,89,l,-1,t) for i,s,l,t in changed])
        updates, _, _ = make_updates(snapshot, recovered, catalog)
        self.assertIn((13,0,result[13]), updates)
        saved = update_state(state, 0, changed, recovered, result, catalog)
        self.assertIn(r'\ref{tanaka2025}', saved['scenes']['0']['rows'][-1]['template'])

    def test_recover_footnotes_with_lost_state_and_stale_numbers(self):
        from citation_state import recover
        rows = [(0,0,0,r'B\cite{tanaka2025}'), (1,30,0,r'A\cite{smith2024}'),
                (2,0,1,'[1] '+ENTRIES['smith2024']+'\n'+r'\ref{tanaka2025}')]
        recovered, catalog, _ = recover(rows, {'version':1,'scenes':{}}, references=ENTRIES)
        result = resolve([(i,s,l,recovered[i]) for i,s,l,t in rows], catalog)[0]
        self.assertEqual(result[2].splitlines(), ['[2] '+ENTRIES['smith2024'], '[1] '+ENTRIES['tanaka2025']])

    def test_added_citation_preserves_converted_context_and_bare_numbers(self):
        from citation_state import recover
        state = {'version':1, 'scenes':{'0':{'entries':ENTRIES,'rows':[
            {'template':r'Existing\cite{smith2024}', 'rendered':'Existing[1]'},
            {'template':r'\cite{smith2024}', 'rendered':'[1]'}]}}}
        rows = [(0,0,0,'Existing[1] '+r'\cite{tanaka2025}'), (1,0,1,'Sample [1]')]
        templates, _, _ = recover(rows, state)
        self.assertEqual(templates[0], r'Existing\cite{smith2024} \cite{tanaka2025}')
        self.assertEqual(templates[1], 'Sample [1]')

    def test_duplicate_bibliography_is_not_guessed(self):
        from citation_state import recover
        with self.assertRaises(CitationError):
            recover([(0,0,0,'[1] Same paper')], {'version':1,'scenes':{}},
                    references={'a':'Same paper','b':'Same paper'})

    def test_import_updates_all_matching_footnotes_and_preserves_missing_keys(self):
        import json
        entries = dict(ENTRIES)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'references.json'
            path.write_text(json.dumps({'smith2024': 'Updated bibliography'}), encoding='utf-8')
            self.assertEqual(import_entries(path, entries), 1)
            self.assertEqual(entries['tanaka2025'], ENTRIES['tanaka2025'])
            template = r'\ref{smith2024}'
            old = pack(template, '[1] ' + ENTRIES['smith2024'], ENTRIES)
            snapshot = Snapshot((1,2,3,4), 0, [Row(0,0,0,59,1,-1,old), Row(1,0,60,89,1,-1,old)])
            changes, rendered, _ = make_updates(snapshot, {0:template, 1:template}, entries)
            self.assertEqual(len(changes), 2)
            self.assertEqual(rendered, {0:'[1] Updated bibliography', 1:'[1] Updated bibliography'})
            path.write_text(json.dumps({'smith2024': 'Updated again'}), encoding='utf-8')
            import_entries(path, entries)
            self.assertEqual(entries['smith2024'], 'Updated again')
            path.write_text('invalid json', encoding='utf-8')
            before = dict(entries)
            with self.assertRaises(ValueError): import_entries(path, entries)
            self.assertEqual(entries, before)

    def test_bibliography_contains_visible_text_only(self):
        entries = {**ENTRIES, 'unused': 'Unused bibliography ' * 500}
        templates = {0:r'\cite{smith2024}', 1:r'\bibliography'}
        snapshot = Snapshot((1,2,3,4), 0, [Row(i,0,0,59,i,-1,t) for i,t in templates.items()])
        changes, _, _ = make_updates(snapshot, templates, entries)
        bibliography = next(text for index, _, text in changes if index == 1)
        self.assertEqual(bibliography, '[1] ' + ENTRIES['smith2024'])
        self.assertNotIn('<?', bibliography)

    def test_external_state_survives_reordering_and_export(self):
        from citation_state import load_state, update_state, save_state, recover
        templates = {0:r'A\cite{smith2024}', 1:r'B\cite{tanaka2025}', 2:r'\ref{smith2024}'}
        rows = [(0,0,1,templates[0]), (1,30,1,templates[1]), (2,0,2,templates[2])]
        rendered = resolve(rows, ENTRIES)[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'project.citations.json'
            state = update_state(load_state(path), 0, rows, templates, rendered, ENTRIES)
            save_state(path, state)
            reordered = [(10,30,1,rendered[0]), (11,0,1,rendered[1]), (12,0,2,rendered[2])]
            recovered, entries, warnings = recover(reordered, load_state(path))
            self.assertFalse(warnings)
            result = resolve([(i,s,l,recovered[i]) for i,s,l,t in reordered], entries)[0]
            self.assertEqual(result[10], 'A[2]')
            self.assertEqual(result[11], 'B[1]')
            source = Path(directory)/'scene.exo'
            output = Path(directory)/'result.pptx'
            source.write_text(HEADER + ''.join(text_object(t, ident=i, start=s+1, end=90, layer=l) for i,s,l,t in reordered), encoding='utf-8')
            convert(source, output, frames=[31], citation_state=path)
            strings = [shape.text for shape in Presentation(output).slides[0].shapes]
            self.assertIn('A[2]', strings)
            self.assertIn('[2] '+ENTRIES['smith2024'], strings)

    def test_long_bibliography_no_longer_pays_metadata_cost(self):
        template = r'\ref{smith2024}'
        entries = {'smith2024': '論文情報'*200}
        snapshot = Snapshot((1,2,3,4),0,[Row(0,0,0,59,1,-1,template)])
        changes, _, _ = make_updates(snapshot,{0:template},entries)
        self.assertEqual(changes[0][2], '[1] '+entries['smith2024'])
        with self.assertRaises(CitationError):
            make_updates(snapshot,{0:template},{'smith2024':'文'*1024})

    def test_old_marker_is_removed_and_ambiguous_state_is_rejected(self):
        from citation_state import recover, load_state, update_state
        template = r'\cite{smith2024}'
        old = pack(template, '[1]', ENTRIES)
        snapshot = Snapshot((1,2,3,4),0,[Row(0,0,0,59,1,-1,old)])
        self.assertEqual(make_updates(snapshot,{0:template},ENTRIES)[0], [(0,0,'[1]')])
        state = {'version':1, 'scenes':{'0':{'entries':ENTRIES,'rows':[
            {'template':template,'rendered':'[1]'}, {'template':r'\cite{tanaka2025}','rendered':'[1]'}]}}}
        with self.assertRaises(CitationError): recover([(0,0,0,'[1]')], state)
        templates, _, _ = recover([(0,0,0,old)], {'version':1,'scenes':{}})
        self.assertEqual(templates[0], template)

    def test_initial_occurrence_and_reordering(self):
        rows = [(0, 31, 1, r'A\cite{smith2024}'), (1, 1, 2, r'B\cite{tanaka2025}'),
                (2, 61, 3, r'脚注\ref{smith2024}'), (3, 1, 4, r'\bibliography')]
        rendered, numbers, _, _ = resolve(rows, ENTRIES)
        self.assertEqual(numbers, {'tanaka2025': 1, 'smith2024': 2})
        self.assertEqual(rendered[0], 'A[2]')
        self.assertIn('[2] Smith', rendered[2])
        self.assertEqual(rendered[3].splitlines()[0], '[1] ' + ENTRIES['tanaka2025'])
        rows[0] = (0, 0, 1, rows[0][3])
        self.assertEqual(resolve(rows, ENTRIES)[1], {'smith2024': 1, 'tanaka2025': 2})

    def test_duplicate_and_multiple_keys(self):
        result, numbers, _, _ = resolve([(0,1,1,r'\cite{smith2024,tanaka2025,smith2024} / \cite{smith2024}')],ENTRIES)
        self.assertEqual(result[0], '[1, 2] / [1]')
        self.assertEqual(len(numbers), 2)

    def test_refs_follow_citations_even_if_footnote_is_earlier(self):
        result, numbers, _, _ = resolve([(0,0,0,r'\ref{smith2024}'),(1,1,0,r'\cite{tanaka2025}')],ENTRIES)
        self.assertEqual(numbers, {'tanaka2025':1,'smith2024':2})

    def test_marker_round_trip_and_renumber_after_reopen(self):
        template = '関連研究' + r'\cite{smith2024}'
        managed = pack(template, '関連研究[2]', ENTRIES)
        self.assertEqual(unpack(managed)[0], template)
        result, numbers, _, _ = resolve([(0,0,0,managed)],None)
        self.assertEqual(result[0], '関連研究[1]')
        self.assertEqual(numbers, {'smith2024':1})

    def test_windows_multiline_text_survives_aviutl_and_exo_normalization(self):
        template = '段落\r\n' + r'\cite{smith2024}'
        managed = pack(template, '段落\r\n[1]', ENTRIES)
        self.assertEqual(unpack(managed)[0], '段落\n' + r'\cite{smith2024}')
        self.assertEqual(unpack(managed.replace('\n', '\r\n'))[2], '段落\n[1]')

    def test_direct_edits_are_detected_and_editor_can_recover_template(self):
        managed = pack(r'\cite{smith2024}', '[1]', ENTRIES) + '変更'
        with self.assertRaises(CitationError): unpack(managed)
        self.assertEqual(unpack(managed,verify=False)[0], r'\cite{smith2024}')

    def test_missing_and_malformed_keys_do_not_silently_render(self):
        for text in [r'\cite{unknown}', r'\cite{}', r'\cite{smith2024', r'\ref{bad key}']:
            with self.subTest(text=text), self.assertRaises(CitationError): resolve([(0,0,0,text)],ENTRIES)

    def test_reference_conflicts_are_explicit_and_catalog_can_override(self):
        a = pack(r'\cite{smith2024}','[1]',{'smith2024':'A'})
        b = pack(r'\cite{smith2024}','[1]',{'smith2024':'B'})
        with self.assertRaises(CitationError): resolve([(0,0,0,a),(1,1,0,b)])
        self.assertEqual(resolve([(0,0,0,a),(1,1,0,b)],{'smith2024':'C'})[2]['smith2024'],'C')

    def test_utf16_limit_and_lua_are_rejected(self):
        for template in ['漢'*1024+r'\cite{smith2024}', '<?return 1?>'+r'\cite{smith2024}', '😀'*600+r'\cite{smith2024}']:
            with self.assertRaises(CitationError): pack(template,template.replace(r'\cite{smith2024}','[1]'),ENTRIES)

    def test_restore_preserves_keys_without_catalog(self):
        template = r'\cite{smith2024}'
        text = pack(template,'[1]',ENTRIES)
        snapshot = Snapshot((1,2,3,4),0,[Row(0,0,0,59,1,-1,text)])
        changes, _, _ = make_updates(snapshot,{0:template},{},restore=True)
        self.assertEqual(changes, [(0,0,template)])

    def test_midpoint_updates_are_rejected(self):
        snapshot = Snapshot((1,2,3,4),0,[Row(0,0,0,59,1,0,r'\cite{smith2024}')])
        with self.assertRaises(CitationError): make_updates(snapshot,{0:r'\cite{smith2024}'},ENTRIES)

    def test_update_packet_keeps_unicode_and_session_token(self):
        snapshot = Snapshot((1,2,3,4),0,[])
        packet = encode_updates(snapshot,[(8,0,'日本語😀[1]')])
        self.assertEqual(struct.unpack_from('<6I',packet),(1,1,2,3,4,1))
        index, filter_index, length = struct.unpack_from('<3I',packet,24)
        self.assertEqual((index,filter_index),(8,0))
        self.assertEqual(length,len('日本語😀[1]'.encode('utf-16-le'))//2)
        self.assertEqual(packet[36:].decode('utf-16-le'),'日本語😀[1]')

    def test_snapshot_packet_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'citation.input'
            text = '日本語'.encode('utf-16-le')
            data = struct.pack('<8I',0x45504349,1,1,2,3,4,0,1)+struct.pack('<6iI',8,0,0,59,1,-1,3)+text
            path.write_bytes(data)
            self.assertEqual(read_snapshot(path).rows[0].text,'日本語')
            path.write_bytes(data[:-1])
            with self.assertRaises(CitationError):read_snapshot(path)

    def test_pptx_resolves_plain_and_managed_text_and_renumbers_globally(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); src = base/'scene.exo'; output = base/'result.pptx'
            template = r'本文\cite{smith2024}'
            managed = pack(template,'本文[2]',ENTRIES)
            content = HEADER+text_object(managed,ident=0,start=1,end=30)
            content += text_object(r'\cite{tanaka2025}',ident=1,start=31,end=90)
            content += text_object(r'\ref{smith2024}',ident=2,start=1,end=90,layer=3)
            src.write_text(content,encoding='utf-8')
            (base/'references.json').write_text(json.dumps(ENTRIES,ensure_ascii=False),encoding='utf-8')
            report=convert(src,output,frames=[31])
            strings=[s.text for s in Presentation(output).slides[0].shapes]
            self.assertIn('[2]',strings) # numbering uses the whole project, not sampled slides
            self.assertIn('[1] '+ENTRIES['smith2024'],strings)
            self.assertFalse(report.warnings)

    def test_default_catalog_does_not_replace_managed_bibliography(self):
        managed = pack(r'\ref{smith2024}', '[1] New bibliography', {'smith2024':'New bibliography'})
        result, _, _, _ = resolve([(0,0,0,managed)],defaults={'smith2024':'Old bibliography'})
        self.assertEqual(result[0], '[1] New bibliography')
        result, _, _, _ = resolve([(0,0,0,managed)],entries={'smith2024':'Explicit bibliography'})
        self.assertEqual(result[0], '[1] Explicit bibliography')

    def test_bad_citation_blocks_approximate_export_as_well(self):
        with tempfile.TemporaryDirectory() as directory:
            src=Path(directory)/'bad.exo'; out=Path(directory)/'bad.pptx'
            src.write_text(HEADER+text_object(r'\cite{unknown}'),encoding='utf-8')
            with self.assertRaises(ConversionError):convert(src,out,allow_approx=True)
            self.assertFalse(out.exists())

if __name__ == '__main__':
    unittest.main()
