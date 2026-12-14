import csv
import json
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from reliability import analyze, load_csv


def formatted(value):
    return 'undefined' if value is None else '{:.6g}'.format(value) if isinstance(value, float) else str(value)


class ReliabilityApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Survey Reliability Analysis')
        self.geometry('1250x850')
        self.headers, self.questions, self.rows, self.items = [], [], [], {}
        self.result = None
        self.source = ''
        self.metadata = tk.StringVar(value='auto')
        self.score = tk.StringVar(value='mean')
        self.missing = tk.StringVar(value='complete')
        self.split = tk.StringVar(value='odd-even')
        self.filter_column = tk.StringVar(value='(none)')
        self.filter_value = tk.StringVar()
        self.completed = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value='Load a full Qualtrics CSV or an ordinary CSV.')
        self.minimum = tk.StringVar(value='0')
        self.maximum = tk.StringVar(value='100')
        self.reverse = tk.BooleanVar()
        self.weight = tk.StringVar(value='1')
        self.half = tk.StringVar(value='A')
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill='x')
        for label, command in [('Load CSV', self.load), ('Investment preset', self.preset),
                               ('Save configuration', self.save_config), ('Load configuration', self.load_config),
                               ('Calculate', self.calculate), ('Export results', self.export)]:
            ttk.Button(bar, text=label, command=command).pack(side='left', padx=3)
        ttk.Label(bar, text='CSV layout:').pack(side='left', padx=(12, 3))
        ttk.Combobox(bar, textvariable=self.metadata, values=['auto', 'qualtrics', 'ordinary'], state='readonly', width=10).pack(side='left')
        ttk.Label(self, textvariable=self.status, padding=8, wraplength=1200).pack(fill='x')
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True, padx=8, pady=8)
        setup = ttk.Frame(tabs, padding=8)
        output = ttk.Frame(tabs, padding=8)
        tabs.add(setup, text='Items and analysis settings')
        tabs.add(output, text='Results')
        self.tabs, self.output_tab = tabs, output
        ttk.Label(setup, text='Select column rows, then Include / update. Item order follows CSV order. Double-click an included item to edit its settings.').pack(anchor='w')
        frame = ttk.Frame(setup)
        frame.pack(fill='both', expand=True)
        columns = ['column', 'name', 'question', 'included', 'reverse', 'bounds', 'weight', 'half', 'example']
        self.tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='extended', height=12)
        for col in columns:
            self.tree.heading(col, text=col.title())
            self.tree.column(col, width=240 if col == 'question' else 160 if col == 'name' else 90, stretch=False)
        y = ttk.Scrollbar(frame, orient='vertical', command=self.tree.yview)
        x = ttk.Scrollbar(frame, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        y.grid(row=0, column=1, sticky='ns')
        x.grid(row=1, column=0, sticky='ew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.tree.bind('<Double-1>', self.edit_item)
        editor = ttk.Frame(setup, padding=(0, 8))
        editor.pack(fill='x')
        for label, variable in [('Minimum', self.minimum), ('Maximum', self.maximum), ('Weight', self.weight)]:
            ttk.Label(editor, text=label).pack(side='left', padx=3)
            ttk.Entry(editor, textvariable=variable, width=8).pack(side='left')
        ttk.Checkbutton(editor, text='Negative / reverse', variable=self.reverse).pack(side='left', padx=10)
        ttk.Label(editor, text='Custom half:').pack(side='left')
        ttk.Combobox(editor, textvariable=self.half, values=['A', 'B'], state='readonly', width=3).pack(side='left')
        ttk.Button(editor, text='Include / update', command=self.include).pack(side='left', padx=6)
        ttk.Button(editor, text='Exclude selected', command=self.exclude).pack(side='left')
        options = ttk.Frame(setup)
        options.pack(fill='x', pady=4)
        for label, variable, values in [('Score', self.score, ['sum', 'mean', 'weighted sum', 'weighted mean']),
                                        ('Missing', self.missing, ['complete', 'item mean']),
                                        ('Split', self.split, ['odd-even', 'first-second', 'custom'])]:
            ttk.Label(options, text=label).pack(side='left', padx=4)
            ttk.Combobox(options, textvariable=variable, values=values, state='readonly', width=16).pack(side='left')
        filters = ttk.Frame(setup)
        filters.pack(fill='x', pady=4)
        ttk.Checkbutton(filters, text='Completed only (Finished or Progress ≥ 100)', variable=self.completed).pack(side='left')
        ttk.Label(filters, text='Filter column:').pack(side='left', padx=8)
        self.filter_combo = ttk.Combobox(filters, textvariable=self.filter_column, values=['(none)'], state='readonly', width=25)
        self.filter_combo.pack(side='left')
        ttk.Label(filters, text='Equals:').pack(side='left', padx=5)
        ttk.Entry(filters, textvariable=self.filter_value, width=20).pack(side='left')
        ttk.Label(setup, text='Text response mapping (JSON; optional), for example {"Strongly disagree": 1, "Strongly agree": 5}').pack(anchor='w', pady=(8, 2))
        self.mapping = tk.Text(setup, height=3)
        self.mapping.insert('1.0', '{}')
        self.mapping.pack(fill='x')
        ttk.Label(setup, text='Complete = exclude responses missing any selected item. Item mean = impute missing cells using the filtered sample.\nFor repeated participant submissions, filter to a phase or prepare independent observations before interpreting p-values.', wraplength=1150).pack(anchor='w', pady=8)
        self.summary = ttk.Frame(output)
        self.summary.pack(fill='x', pady=(0, 12))
        self.result_tabs = ttk.Notebook(output)
        self.result_tabs.pack(fill='both', expand=True)
        diagnostics = ttk.Frame(self.result_tabs, padding=12)
        correlations = ttk.Frame(self.result_tabs, padding=12)
        report = ttk.Frame(self.result_tabs, padding=8)
        self.result_tabs.add(diagnostics, text='Item diagnostics')
        self.result_tabs.add(correlations, text='Inter-item correlations')
        self.result_tabs.add(report, text='Full report and notes')
        ttk.Label(diagnostics, text='Item diagnostics', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(diagnostics, text='Corrected r excludes the item from the total. P-values are two-sided and unadjusted.',
                  foreground='#526174').pack(anchor='w', pady=(4, 12))
        style = ttk.Style(self)
        style.configure('Diagnostics.Treeview', rowheight=34, font=('Segoe UI', 10))
        style.configure('Diagnostics.Treeview.Heading', font=('Segoe UI', 10, 'bold'))
        table = ttk.Frame(diagnostics)
        table.pack(fill='both', expand=True)
        fields = [('item', 'Item', 285), ('mean', 'Mean', 85), ('sd', 'SD', 85),
                  ('item_total_r', 'Item-total r', 110), ('item_total_p', 'p (item-total)', 120),
                  ('corrected_r', 'Corrected r', 110), ('corrected_p', 'p (corrected)', 120),
                  ('alpha_if_deleted', 'Alpha if deleted', 135)]
        self.diagnostics = ttk.Treeview(table, columns=[f[0] for f in fields],
                                        show='headings', style='Diagnostics.Treeview')
        for key, title, width in fields:
            self.diagnostics.heading(key, text=title)
            self.diagnostics.column(key, width=width, minwidth=width, anchor='w' if key == 'item' else 'e', stretch=key == 'item')
        self.diagnostics.tag_configure('even', background='#f0f5fa')
        self.diagnostics.tag_configure('odd', background='#ffffff')
        self._scrollable(table, self.diagnostics)
        ttk.Label(correlations, text='Inter-item correlations', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(correlations, text='Pearson r  |  Red: negative   ·   White: zero   ·   Blue: positive   |   —: undefined',
                  foreground='#526174').pack(anchor='w', pady=(4, 12))
        heatmap = ttk.Frame(correlations)
        heatmap.pack(fill='both', expand=True)
        self.heatmap = tk.Canvas(heatmap, background='white', highlightthickness=0)
        self._scrollable(heatmap, self.heatmap)
        self.output = tk.Text(report, wrap='none', font=('Consolas', 10))
        out_y = ttk.Scrollbar(report, orient='vertical', command=self.output.yview)
        out_x = ttk.Scrollbar(report, orient='horizontal', command=self.output.xview)
        self.output.configure(yscrollcommand=out_y.set, xscrollcommand=out_x.set)
        self.output.grid(row=0, column=0, sticky='nsew')
        out_y.grid(row=0, column=1, sticky='ns')
        out_x.grid(row=1, column=0, sticky='ew')
        report.rowconfigure(0, weight=1)
        report.columnconfigure(0, weight=1)

    @staticmethod
    def _scrollable(frame, widget):
        vertical = ttk.Scrollbar(frame, orient='vertical', command=widget.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=widget.xview)
        widget.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        widget.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

    def render_results(self, result):
        for child in self.summary.winfo_children():
            child.destroy()
        metrics = [('Responses', result['n']), ("Cronbach's alpha", result['alpha']),
                   ('Average inter-item r', result['average_inter_item_r']),
                   ('Split-half r', result['split_r']), ('Spearman–Brown', result['spearman_brown'])]
        for index, (title, value) in enumerate(metrics):
            card = ttk.LabelFrame(self.summary, text=title, padding=(16, 10))
            card.grid(row=0, column=index, sticky='nsew', padx=(0 if index == 0 else 8, 0))
            self.summary.columnconfigure(index, weight=1)
            display = '—' if value is None else '{:.3f}'.format(value) if isinstance(value, float) else str(value)
            ttk.Label(card, text=display, font=('Segoe UI', 21, 'bold'), foreground='#183f64').pack(anchor='w')
        self.diagnostics.delete(*self.diagnostics.get_children())
        keys = self.diagnostics['columns']
        for index, item in enumerate(result['items']):
            values = []
            for key in keys:
                value = item[key]
                if key == 'item':
                    values.append(value)
                elif value is None:
                    values.append('—')
                elif key.endswith('_p'):
                    values.append('{:.2e}'.format(value) if 0 < value < .001 else '{:.4f}'.format(value))
                else:
                    values.append('{:.3f}'.format(value))
            self.diagnostics.insert('', 'end', values=values, tags=('even' if index % 2 == 0 else 'odd',))
        canvas = self.heatmap
        canvas.delete('all')
        labels = [item['item'] for item in result['items']]
        left, top, cell = 300, 48, 74
        canvas.create_text(16, top/2, text='Item / Pearson r', anchor='w', fill='#526174', font=('Segoe UI', 10, 'bold'))
        for j in range(len(labels)):
            canvas.create_text(left+j*cell+cell/2, top/2, text='I{}'.format(j+1), font=('Segoe UI', 10, 'bold'), fill='#243b53')
        for i, (label, row) in enumerate(zip(labels, result['correlations'])):
            canvas.create_rectangle(0, top+i*cell, left, top+(i+1)*cell, fill='#f0f5fa' if i % 2 == 0 else '#ffffff', outline='white')
            canvas.create_text(12, top+i*cell+cell/2, text='I{}  {}'.format(i+1, label), anchor='w',
                               width=left-24, font=('Segoe UI', 10), fill='#243b53')
            for j, value in enumerate(row):
                if value is None:
                    color, foreground = '#edf0f3', '#697586'
                elif i == j:
                    color, foreground = '#e3e9ef', '#526174'
                else:
                    target = (39, 100, 155) if value >= 0 else (185, 64, 67)
                    strength = min(1, abs(value))
                    color = '#{:02x}{:02x}{:02x}'.format(*(round(255+(channel-255)*strength) for channel in target))
                    foreground = 'white' if strength > .65 else '#243b53'
                x, y = left+j*cell, top+i*cell
                canvas.create_rectangle(x, y, x+cell, y+cell, fill=color, outline='white', width=2)
                canvas.create_text(x+cell/2, y+cell/2, text='—' if value is None else '{:.3f}'.format(value),
                                   fill=foreground, font=('Segoe UI', 11, 'bold'))
        legend_y = top+len(labels)*cell+30
        canvas.create_text(12, legend_y, text='Color scale', anchor='w', font=('Segoe UI', 10, 'bold'), fill='#526174')
        for j in range(101):
            value = (j-50)/50
            target = (39, 100, 155) if value >= 0 else (185, 64, 67)
            color = '#{:02x}{:02x}{:02x}'.format(*(round(255+(c-255)*abs(value)) for c in target))
            canvas.create_rectangle(115+j*3, legend_y-8, 118+j*3, legend_y+8, fill=color, outline=color)
        for x, label in [(115, '−1'), (265, '0'), (415, '+1')]:
            canvas.create_text(x, legend_y+23, text=label, fill='#526174', font=('Segoe UI', 9))
        canvas.configure(scrollregion=(0, 0, max(460, left+len(labels)*cell), legend_y+45))
        canvas.xview_moveto(0)
        canvas.yview_moveto(0)

    def guard(self, action):
        try:
            action()
        except Exception as exc:
            messagebox.showerror('Survey reliability', str(exc))

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for index, name in enumerate(self.headers):
            item = self.items.get(index)
            example = next((r[index] for r in self.rows if r[index].strip()), '')
            self.tree.insert('', 'end', iid=str(index), values=(index+1, name, self.questions[index] if index < len(self.questions) else '',
                             'Yes' if item else '', 'Yes' if item and item['reverse'] else '',
                             '{}–{}'.format(item['minimum'], item['maximum']) if item else '',
                             item['weight'] if item else '', item['half'] if item else '', example))

    def load(self):
        path = filedialog.askopenfilename(filetypes=[('CSV', '*.csv')])
        if not path:
            return
        def action():
            headers, questions, rows = load_csv(path, self.metadata.get())
            self.headers, self.questions, self.rows = headers, questions, rows
            self.source, self.items, self.result = path, {}, None
            self.filter_column.set('(none)')
            self.filter_combo['values'] = ['(none)'] + ['{}: {}'.format(i+1, h) for i, h in enumerate(headers)]
            self.refresh()
            self.status.set('{} — {} responses, {} columns'.format(path, len(rows), len(headers)))
        self.guard(action)

    def include(self):
        def action():
            low, high, weight = float(self.minimum.get()), float(self.maximum.get()), float(self.weight.get())
            if not all(math.isfinite(v) for v in (low, high, weight)) or low >= high or weight < 0:
                raise ValueError('Use finite bounds with minimum < maximum and a nonnegative weight.')
            for selected in self.tree.selection():
                i = int(selected)
                self.items[i] = dict(index=i, label='{}: {}'.format(i+1, self.headers[i]), reverse=self.reverse.get(),
                                     minimum=low, maximum=high, weight=weight, half=self.half.get())
            self.refresh()
        self.guard(action)

    def exclude(self):
        for selected in self.tree.selection():
            self.items.pop(int(selected), None)
        self.refresh()

    def edit_item(self, event):
        selected = self.tree.identify_row(event.y)
        if selected and int(selected) in self.items:
            item = self.items[int(selected)]
            for variable, key in [(self.minimum, 'minimum'), (self.maximum, 'maximum'), (self.weight, 'weight'),
                                  (self.reverse, 'reverse'), (self.half, 'half')]:
                variable.set(item[key])

    def preset(self):
        def action():
            expected = ['QID172104296{}_1'.format(i) for i in range(3, 9)]
            if not all(h in self.headers for h in expected):
                raise ValueError('Investment preset requires the six QID1721042963_1 through QID1721042968_1 columns. Select items manually for other exports.')
            self.items = {}
            for j, name in enumerate(expected):
                i = self.headers.index(name)
                self.items[i] = dict(index=i, label='{}: {}'.format(i+1, name), reverse=False,
                                     minimum=0.0, maximum=100.0, weight=1.0, half='A' if j % 2 == 0 else 'B')
            self.score.set('mean')
            self.refresh()
            self.status.set('Investment: six 0–100 items, mean score. All items initially positive; set negative items according to your questionnaire.')
        self.guard(action)

    def configuration(self):
        return dict(version=1, headers=self.headers, metadata=self.metadata.get(),
                    items=[self.items[i] for i in sorted(self.items)], score=self.score.get(), missing=self.missing.get(),
                    split=self.split.get(), completed=self.completed.get(), filter_column=self.filter_column.get(),
                    filter_value=self.filter_value.get(), text_map=json.loads(self.mapping.get('1.0', 'end')))

    def save_config(self):
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='survey_configuration.json')
        if path:
            def action():
                config = self.configuration()
                with open(path, 'w', encoding='utf-8') as handle:
                    json.dump(config, handle, indent=2)
            self.guard(action)

    def load_config(self):
        path = filedialog.askopenfilename(filetypes=[('Configuration', '*.json')])
        if not path:
            return
        def action():
            with open(path, encoding='utf-8') as handle:
                config = json.load(handle)
            if not self.headers or config['headers'] != self.headers:
                raise ValueError('Load a CSV with the same columns and order as this configuration first.')
            items = {item['index']: item for item in config['items']}
            if any(i < 0 or i >= len(self.headers) for i in items):
                raise ValueError('Invalid item column index.')
            for key in ('score', 'missing', 'split', 'completed', 'filter_column', 'filter_value', 'metadata'):
                getattr(self, key).set(config[key])
            self.mapping.delete('1.0', 'end')
            self.mapping.insert('1.0', json.dumps(config['text_map']))
            self.items = items
            self.refresh()
        self.guard(action)

    def calculate(self):
        def action():
            config = self.configuration()
            if not isinstance(config['text_map'], dict):
                raise ValueError('Text response mapping must be a JSON object.')
            indices = {h.lower(): i for i, h in enumerate(self.headers)}
            finished, progress = indices.get('finished'), indices.get('progress')
            if config['completed'] and finished is None and progress is None:
                raise ValueError('No Finished or Progress column. Uncheck Completed only to analyze this CSV.')
            selected, source_numbers = [], []
            filter_idx = None if config['filter_column'] == '(none)' else int(config['filter_column'].split(':', 1)[0])-1
            for number, row in enumerate(self.rows, 1):
                if config['completed']:
                    done = finished is not None and row[finished].strip().lower() in ('true', '1')
                    try:
                        done = done or (progress is not None and float(row[progress]) >= 100)
                    except ValueError:
                        pass
                    if not done:
                        continue
                if filter_idx is not None and row[filter_idx].strip() != config['filter_value'].strip():
                    continue
                selected.append(row)
                source_numbers.append(number)
            result = analyze(selected, config['items'], config['score'], config['missing'], config['split'], config['text_map'])
            result['source_response_numbers'] = [source_numbers[n-1] for n in result['retained_response_numbers']]
            result['loaded_responses'] = len(self.rows)
            result['filtered_out'] = len(self.rows)-len(selected)
            result['configuration'] = config
            result['source'] = self.source
            self.result = result
            lines = ['SURVEY RELIABILITY', 'Source: '+self.source,
                     'Score: {}; missing: {}; split: {}'.format(config['score'], config['missing'], config['split']),
                     'Loaded: {}; filtered out: {}; missing-data exclusions: {}; analyzed: {}'.format(len(self.rows), result['filtered_out'], result['excluded'], result['n']), '']
            for key in ('alpha', 'average_inter_item_r', 'valid_item_pairs', 'split_r', 'spearman_brown'):
                lines.append('{}: {}'.format(key, formatted(result[key])))
            lines += ['', 'ITEM DIAGNOSTICS (p-values are unadjusted)',
                      'Item\tMean\tSD\tItem–total r\tp\tCorrected r\tp\tAlpha if deleted']
            for item in result['items']:
                lines.append('\t'.join(formatted(item[k]) for k in ('item', 'mean', 'sd', 'item_total_r', 'item_total_p', 'corrected_r', 'corrected_p', 'alpha_if_deleted')))
            lines += ['', 'INTER-ITEM CORRELATIONS', '\t'+'\t'.join(i['label'] for i in config['items'])]
            for item, row in zip(config['items'], result['correlations']):
                lines.append(item['label']+'\t'+'\t'.join(formatted(v) for v in row))
            lines += ['', 'SPLIT ASSIGNMENT'] + [i['label']+': '+h for i, h in zip(config['items'], result['split_assignment'])]
            lines += ['', 'NOTES', 'These statistics assess internal consistency; they do not establish construct validity.'] + result['notes']
            self.output.delete('1.0', 'end')
            self.output.insert('1.0', '\n'.join(lines))
            self.render_results(result)
            self.tabs.select(self.output_tab)
            self.status.set('Analysis complete. Exports use this calculation and its saved settings; recalculate after changing settings.')
        self.guard(action)

    def export(self):
        if self.result is None:
            messagebox.showinfo('Export', 'Calculate results first.')
            return
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='reliability_results.json',
                                          filetypes=[('Full results JSON', '*.json'), ('Item diagnostics CSV', '*.csv'), ('Readable report', '*.txt')])
        if not path:
            return
        def action():
            with open(path, 'w', newline='', encoding='utf-8') as handle:
                if path.lower().endswith('.csv'):
                    writer = csv.DictWriter(handle, fieldnames=list(self.result['items'][0]))
                    writer.writeheader()
                    writer.writerows(self.result['items'])
                elif path.lower().endswith('.txt'):
                    handle.write(self.output.get('1.0', 'end'))
                else:
                    json.dump(self.result, handle, indent=2, allow_nan=False)
        self.guard(action)


def main():
    ReliabilityApp().mainloop()


if __name__ == '__main__':
    main()
