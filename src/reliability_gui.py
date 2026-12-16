import csv
import json
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from reliability import analyze, load_csv, monte_carlo_alpha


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
        self.simulation_participant = tk.StringVar(value='(select participant ID column)')
        self.simulation_iterations = tk.StringVar(value='1000')
        self.simulation = None
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill='x')
        data_actions = ttk.LabelFrame(bar, text='Data', padding=4)
        data_actions.pack(side='left', padx=(0, 6))
        ttk.Button(data_actions, text='Load CSV', command=self.load).pack(side='left', padx=2)
        ttk.Label(data_actions, text='CSV layout:').pack(side='left', padx=(8, 3))
        ttk.Combobox(data_actions, textvariable=self.metadata, values=['auto', 'qualtrics', 'ordinary'], state='readonly', width=10).pack(side='left')
        configurations = ttk.LabelFrame(bar, text='Configuration', padding=4)
        configurations.pack(side='left', padx=6)
        ttk.Button(configurations, text='Investment preset', command=self.preset).pack(side='left', padx=2)
        ttk.Button(configurations, text='Save configuration', command=self.save_config).pack(side='left', padx=2)
        ttk.Button(configurations, text='Load configuration', command=self.load_config).pack(side='left', padx=2)
        analysis_actions = ttk.LabelFrame(bar, text='Analysis', padding=4)
        analysis_actions.pack(side='left', padx=6)
        ttk.Button(analysis_actions, text='Calculate', command=self.calculate).pack(side='left', padx=2)
        ttk.Button(analysis_actions, text='Export results', command=self.export).pack(side='left', padx=2)
        ttk.Button(bar, text='?', width=3, command=self.show_help).pack(side='right', padx=2)
        ttk.Label(self, textvariable=self.status, padding=8, wraplength=1200).pack(fill='x')
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True, padx=8, pady=8)
        setup = ttk.Frame(tabs, padding=8)
        output = ttk.Frame(tabs, padding=8)
        simulation = ttk.Frame(tabs, padding=8)
        tabs.add(setup, text='Configuration')
        tabs.add(output, text='Results')
        tabs.add(simulation, text='Monte Carlo alpha')
        self.tabs, self.output_tab, self.simulation_tab = tabs, output, simulation
        configuration = ttk.LabelFrame(setup, text='Analysis configuration', padding=10)
        configuration.pack(fill='both', expand=True)
        ttk.Label(configuration, text='Configure the selected items, scoring method, and response filters before calculating. Item order follows the CSV. Double-click an included item to edit it.', wraplength=1150).pack(anchor='w')
        ttk.Label(configuration, text='Important: Investment preset is only for the HRI Investment Scale. For any other questionnaire, select the correct item columns and configure their bounds, direction, and scoring manually before analysis.', foreground='#9c2f21', wraplength=1150).pack(anchor='w', pady=(6, 8))
        frame = ttk.Frame(configuration)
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
        editor = ttk.LabelFrame(configuration, text='1. Selected-item settings', padding=8)
        editor.pack(fill='x', pady=(8, 4))
        ttk.Label(editor, text='Select rows in the table first. Bounds define valid values; use reverse only for negatively worded items. Leave weight at 1 unless an item intentionally counts more. Custom half is used only when Split is custom.').pack(anchor='w', pady=(0, 6))
        for label, variable in [('Minimum', self.minimum), ('Maximum', self.maximum), ('Weight', self.weight)]:
            ttk.Label(editor, text=label).pack(side='left', padx=3)
            ttk.Entry(editor, textvariable=variable, width=8).pack(side='left')
        ttk.Checkbutton(editor, text='Negative / reverse', variable=self.reverse).pack(side='left', padx=10)
        ttk.Label(editor, text='Custom half:').pack(side='left')
        ttk.Combobox(editor, textvariable=self.half, values=['A', 'B'], state='readonly', width=3).pack(side='left')
        ttk.Button(editor, text='Include / update', command=self.include).pack(side='left', padx=6)
        ttk.Button(editor, text='Exclude selected', command=self.exclude).pack(side='left')
        options = ttk.LabelFrame(configuration, text='2. Scoring and reliability method', padding=8)
        options.pack(fill='x', pady=4)
        ttk.Label(options, text='Score creates the survey total. Missing chooses complete-case exclusion or item-mean imputation. Split chooses the two halves used for split-half reliability.').pack(anchor='w', pady=(0, 6))
        for label, variable, values in [('Score', self.score, ['sum', 'mean', 'weighted sum', 'weighted mean']),
                                        ('Missing', self.missing, ['complete', 'item mean']),
                                        ('Split', self.split, ['odd-even', 'first-second', 'custom'])]:
            ttk.Label(options, text=label).pack(side='left', padx=4)
            ttk.Combobox(options, textvariable=variable, values=values, state='readonly', width=16).pack(side='left')
        filters = ttk.LabelFrame(configuration, text='3. Response filters', padding=8)
        filters.pack(fill='x', pady=4)
        ttk.Label(filters, text='Keep only completed responses and/or analyze an exact subgroup, such as one experimental phase or condition.').pack(anchor='w', pady=(0, 6))
        ttk.Checkbutton(filters, text='Completed only (Finished or Progress ≥ 100)', variable=self.completed).pack(side='left')
        ttk.Label(filters, text='Filter column:').pack(side='left', padx=8)
        self.filter_combo = ttk.Combobox(filters, textvariable=self.filter_column, values=['(none)'], state='readonly', width=25)
        self.filter_combo.pack(side='left')
        ttk.Label(filters, text='Equals:').pack(side='left', padx=5)
        ttk.Entry(filters, textvariable=self.filter_value, width=20).pack(side='left')
        mapping_area = ttk.LabelFrame(configuration, text='4. Text response mapping (optional)', padding=8)
        mapping_area.pack(fill='x', pady=(4, 0))
        ttk.Label(mapping_area, text='Use JSON only for text responses, for example {"Strongly disagree": 1, "Strongly agree": 5}.').pack(anchor='w')
        self.mapping = tk.Text(mapping_area, height=3)
        self.mapping.insert('1.0', '{}')
        self.mapping.pack(fill='x')
        ttk.Label(configuration, text='Complete excludes responses missing any selected item. Item mean imputes missing cells using the filtered sample. For repeated participant submissions, filter to a phase or prepare independent observations before interpreting p-values. Use the ? button for a full guide.', wraplength=1150).pack(anchor='w', pady=8)
        self._build_simulation_tab(simulation)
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

    def _build_simulation_tab(self, parent):
        ttk.Label(parent, text='Monte Carlo alpha for repeated responses', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(parent, text='For each repetition, the tool randomly selects one complete response from each participant, then calculates Cronbach’s alpha. This avoids treating repeated responses from one person as independent participants. The displayed distribution is empirical; it is not assumed to be normal.', wraplength=1150).pack(anchor='w', pady=(4, 10))
        controls = ttk.LabelFrame(parent, text='Simulation configuration', padding=8)
        controls.pack(fill='x')
        ttk.Label(controls, text='Participant ID column:').pack(side='left')
        self.simulation_participant_combo = ttk.Combobox(controls, textvariable=self.simulation_participant, state='readonly', width=34)
        self.simulation_participant_combo.pack(side='left', padx=(4, 14))
        ttk.Label(controls, text='Repetitions:').pack(side='left')
        ttk.Combobox(controls, textvariable=self.simulation_iterations, values=['100', '1000', '10000'], state='readonly', width=8).pack(side='left', padx=4)
        ttk.Button(controls, text='Run simulation', command=self.run_simulation).pack(side='left', padx=8)
        ttk.Label(parent, text='The current item configuration and response filters are used. Rows missing a selected item, or a participant ID, are excluded from this simulation.', foreground='#526174', wraplength=1150).pack(anchor='w', pady=(8, 10))
        chart_box = ttk.LabelFrame(parent, text='Empirical distribution of Cronbach’s alpha', padding=8)
        chart_box.pack(fill='x', pady=(0, 10))
        self.simulation_chart = tk.Canvas(chart_box, height=270, background='white', highlightthickness=0)
        self.simulation_chart.pack(fill='x', expand=True)
        self.simulation_chart.bind('<Configure>', lambda event: self._render_simulation_chart() if self.simulation else None)
        tables = ttk.Frame(parent)
        tables.pack(fill='both', expand=True)
        summary_box = ttk.LabelFrame(tables, text='Simulation summary', padding=8)
        summary_box.pack(side='left', fill='both', expand=True, padx=(0, 6))
        self.simulation_summary = ttk.Treeview(summary_box, columns=('metric', 'value'), show='headings', height=11)
        self.simulation_summary.heading('metric', text='Metric')
        self.simulation_summary.heading('value', text='Value')
        self.simulation_summary.column('metric', width=230, anchor='w')
        self.simulation_summary.column('value', width=160, anchor='e')
        self.simulation_summary.pack(fill='both', expand=True)
        distribution_box = ttk.LabelFrame(tables, text='Alpha distribution (10 equal-width bins)', padding=8)
        distribution_box.pack(side='left', fill='both', expand=True, padx=(6, 0))
        self.simulation_distribution = ttk.Treeview(distribution_box, columns=('range', 'count', 'percent'), show='headings', height=11)
        for key, title, width in [('range', 'Alpha range', 180), ('count', 'Count', 100), ('percent', 'Percent', 100)]:
            self.simulation_distribution.heading(key, text=title)
            self.simulation_distribution.column(key, width=width, anchor='e' if key != 'range' else 'w')
        self.simulation_distribution.pack(fill='both', expand=True)

    def _render_simulation_chart(self):
        canvas = self.simulation_chart
        canvas.delete('all')
        result = self.simulation
        if not result:
            return
        width, height = max(canvas.winfo_width(), 760), max(canvas.winfo_height(), 270)
        left, right, top, bottom = 58, 28, 30, 52
        plot_width, plot_height = width-left-right, height-top-bottom
        values = result['draws']
        data_min, data_max = result['minimum'], result['maximum']
        spread = max(data_max-data_min, .02)
        axis_min = data_min - .08*spread
        axis_max = data_max + .08*spread
        if data_min >= 0:
            axis_min = max(0, axis_min)
        if data_max <= 1:
            axis_max = min(1, axis_max)
        if axis_max <= axis_min:
            axis_min, axis_max = data_min-.01, data_max+.01
        bins = 30
        counts = [0] * bins
        for value in values:
            index = min(bins-1, max(0, int((value-axis_min)/(axis_max-axis_min)*bins)))
            counts[index] += 1
        max_count = max(counts) or 1
        canvas.create_text(left, 12, text='{} repetitions · {} valid alpha values'.format(result['iterations'], len(values)),
                           anchor='w', fill='#667085', font=('Segoe UI', 10))
        canvas.create_line(left, top+plot_height, left+plot_width, top+plot_height, fill='#8d99a6', width=2)
        bar_width = plot_width / bins
        for index, count in enumerate(counts):
            bar_left = left + index*bar_width + 1
            bar_right = left + (index+1)*bar_width - 1
            bar_top = top + plot_height - (count/max_count)*plot_height
            canvas.create_rectangle(bar_left, bar_top, bar_right, top+plot_height, fill='#5b95c8', outline='#5b95c8')
        for index in range(6):
            value = axis_min + index*(axis_max-axis_min)/5
            x = left + index*plot_width/5
            canvas.create_line(x, top+plot_height, x, top+plot_height+5, fill='#8d99a6')
            canvas.create_text(x, top+plot_height+19, text='{:.2f}'.format(value), fill='#344054', font=('Segoe UI', 9))
        mean_x = left + (result['mean']-axis_min)/(axis_max-axis_min)*plot_width
        canvas.create_line(mean_x, top, mean_x, top+plot_height, fill='#e67e00', width=3, dash=(7, 5))
        canvas.create_text(mean_x+6, top+8, text='Mean = {:.3f}'.format(result['mean']), anchor='w', fill='#c96c00', font=('Segoe UI', 11, 'bold'))
        canvas.create_text(left+plot_width/2, height-12, text="Cronbach's alpha", fill='#1d2939', font=('Segoe UI', 11))
        canvas.create_text(left, top+plot_height+42, text='Distribution is empirical; it is not assumed to be normal.', anchor='w', fill='#667085', font=('Segoe UI', 9))

    def filtered_rows(self, config):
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
        return selected, source_numbers

    def run_simulation(self):
        def action():
            if not self.headers:
                raise ValueError('Load a CSV first.')
            if self.simulation_participant.get().startswith('('):
                raise ValueError('Choose the column that identifies each participant.')
            if not messagebox.askokcancel(
                'Confirm simulation configuration',
                'The simulation uses the current item configuration and response filters. The Investment preset is only for the HRI Investment Scale; manually confirm all settings for another survey.\n\nContinue with the current configuration?'
            ):
                return
            config = self.configuration()
            participant_index = int(self.simulation_participant.get().split(':', 1)[0])-1
            rows, _ = self.filtered_rows(config)
            self.status.set('Running Monte Carlo alpha simulation...')
            self.update_idletasks()
            result = monte_carlo_alpha(rows, config['items'], participant_index,
                                       int(self.simulation_iterations.get()), config['text_map'])
            self.simulation = result
            self.render_simulation(result)
            self.tabs.select(self.simulation_tab)
            self.status.set('Monte Carlo simulation complete: {} valid alpha values from {} repetitions.'.format(len(result['draws']), result['iterations']))
        self.guard(action)

    def render_simulation(self, result):
        self._render_simulation_chart()
        self.simulation_summary.delete(*self.simulation_summary.get_children())
        values = [('Unique participants', result['participants']), ('Eligible responses', result['eligible_responses']),
                  ('Excluded responses', result['excluded_responses']), ('Repetitions', result['iterations']),
                  ('Valid alpha values', len(result['draws'])), ('Undefined alpha values', result['undefined']),
                  ('Mean alpha', result['mean']), ('SD of alpha', result['sd']), ('Minimum alpha', result['minimum']),
                  ('2.5th percentile', result['p025']), ('Median alpha', result['median']), ('97.5th percentile', result['p975']),
                  ('Maximum alpha', result['maximum'])]
        for metric, value in values:
            display = '{:.4f}'.format(value) if isinstance(value, float) else str(value)
            self.simulation_summary.insert('', 'end', values=(metric, display))
        self.simulation_distribution.delete(*self.simulation_distribution.get_children())
        low, high = result['minimum'], result['maximum']
        counts = [0] * 10
        if low == high:
            counts[0] = len(result['draws'])
        else:
            width = (high-low) / 10
            for value in result['draws']:
                counts[min(9, int((value-low) / width))] += 1
        for index, count in enumerate(counts):
            start = low if low == high else low + index * (high-low) / 10
            end = high if low == high else low + (index+1) * (high-low) / 10
            self.simulation_distribution.insert('', 'end', values=('{:.4f} to {:.4f}'.format(start, end), count,
                                                                      '{:.1f}%'.format(100*count/len(result['draws']))))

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

    def show_help(self):
        help_window = tk.Toplevel(self)
        help_window.title('Reliability analysis help')
        help_window.geometry('760x620')
        help_window.transient(self)
        help_window.grab_set()
        body = tk.Text(help_window, wrap='word', padx=16, pady=16, font=('Segoe UI', 10))
        scroll = ttk.Scrollbar(help_window, orient='vertical', command=body.yview)
        body.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        body.pack(fill='both', expand=True)
        body.insert('1.0', """Survey Reliability Analysis

1. Load data
Use Load CSV to open a Qualtrics or ordinary CSV. CSV layout normally stays on auto; choose Qualtrics or ordinary only when auto detection is unsuitable. The table shows each column, question text, and an example response.

2. Select items
Select one or more rows in the table, set their response bounds, optional weight, reverse scoring, and custom split-half assignment, then choose Include / update. Double-click an included item to load its settings. Exclude selected removes chosen items from the analysis.

3. Configure the analysis
Score controls how selected items become a total (sum, mean, weighted sum, or weighted mean). Missing controls complete-case exclusion or item-mean imputation. Split selects the split-half method; use custom only after assigning each included item to half A or B.

4. Filter responses
Completed only retains responses marked Finished or with Progress at least 100. Filter column and Equals let you analyze a specific phase, condition, or other exact value. Text response mapping converts label responses such as agreement options into numbers.

5. Run and export
Calculate opens the Results tab with alpha, correlations, split-half results, diagnostics, and notes. Export results saves the latest calculation as full JSON, item-diagnostics CSV, or a readable TXT report. Recalculate after changing settings.

Configuration buttons
Investment preset is only for the HRI Investment Scale: it selects that scale's six known investment items, uses 0–100 bounds and a mean score, and assigns alternating custom halves. For another survey, select and configure items manually. Confirm item directions for your questionnaire. Save configuration stores the selected columns and settings as JSON. Load configuration requires that the currently loaded CSV has the same columns in the same order.

Interpretation
Reliability statistics assess internal consistency; they do not establish validity. P-values assume independent observations, so filter repeated submissions appropriately before interpreting them.
""")
        body.configure(state='disabled')
        ttk.Button(help_window, text='Close', command=help_window.destroy).pack(pady=8)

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
            self.source, self.items, self.result, self.simulation = path, {}, None, None
            self.filter_column.set('(none)')
            self.filter_combo['values'] = ['(none)'] + ['{}: {}'.format(i+1, h) for i, h in enumerate(headers)]
            participant_values = ['{}: {}'.format(i+1, h) for i, h in enumerate(headers)]
            self.simulation_participant_combo['values'] = participant_values
            id_index = next((i for i, header in enumerate(headers) if header.strip().lower() in ('id', 'participant id', 'participant_id')), None)
            self.simulation_participant.set(participant_values[id_index] if id_index is not None else '(select participant ID column)')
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
            approved = messagebox.askokcancel(
                'Confirm configuration',
                'Review the Configuration tab before continuing. The Investment preset is only for the HRI Investment Scale; for any other survey, manually confirm the selected items, response bounds, reverse scoring, score method, and filters.\n\nContinue with the current configuration?'
            )
            if not approved:
                return
            config = self.configuration()
            if not isinstance(config['text_map'], dict):
                raise ValueError('Text response mapping must be a JSON object.')
            selected, source_numbers = self.filtered_rows(config)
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
