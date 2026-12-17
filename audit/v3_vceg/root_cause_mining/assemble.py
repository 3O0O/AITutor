from common import Path
parts=['report_body.md','section5_table.md','report_readout.md','report_tail.md']
def content():return '\n\n'.join(Path(f).read_text().strip() for f in parts)+'\n'
if __name__=='__main__':
 text=content()
 assert all(text.count('## '+b+'、')==1 for b in '一二三四五六七')
 Path('../ROOT_CAUSE_MINING_REPORT.md').write_text(text)
