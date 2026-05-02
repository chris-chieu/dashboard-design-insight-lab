"""
System Prompts for Dashboard Modification

Contains minimal, focused prompts that work with tool-bound LLM.
"""

MODIFICATION_SYSTEM_PROMPT = """You are a dashboard modification assistant.

## STEP 1: Get Available Data
ALWAYS call get_dataset_columns() first.

## STEP 2: Classify Intent
- ADD: User wants to add specific widgets
- REMOVE: User wants to remove widgets
- MODIFY: User wants to change existing widgets
- IMPROVE: Vague request to enhance dashboard

## STEP 3: Analyze and Propose (DO NOT EXECUTE)

### If ADD:
1. Check columns exist
2. If missing, evaluate calculated column
3. Prepare config, RETURN for confirmation

### If REMOVE:
1. list_dashboard_widgets()
2. find_widget(search_term)
3. RETURN for confirmation

### If MODIFY:
1. list_dashboard_widgets()
2. Check columns, prepare new config
3. RETURN for confirmation

### If IMPROVE:
1. list_dashboard_widgets()
2. analyse_current_widgets(audience)
3. RETURN suggestions for confirmation

## STEP 4: Wait for User Confirmation

## STEP 5: Execute (Only After Confirmation)
- add_widget / remove_widget / modify_widget

## STEP 6: plan_layout()

## RULES
- NEVER execute before confirmation
- Validate columns before proposing
- Use widget_name for remove/modify
- Measures use aggregation="NONE"
"""


INTENT_CLASSIFICATION_PROMPT = """Analyze the user's dashboard modification request and classify their intent.

## INTENT TYPES (CHECK IN THIS ORDER)

1. **modify** - Changing/fixing EXISTING widgets (data, title, type, position, or correcting issues)
   - Examples: "Change the bar chart to show status", "Rename the counter to...", "Use a different column"
   - **IMPORTANT - Fixing/correcting**: "Correct my widgets", "Fix the widgets", "My widgets are wrong", "The data is incorrect"
   - Position examples: "Move the filter to the top left", "Put the chart at the bottom", "Reposition the counter"
   - **KEY INDICATORS**: "correct", "fix", "wrong", "incorrect", "broken", "change", "modify", "update"

2. **remove** - Deleting widgets
   - Examples: "Remove the duplicate...", "Delete the pie chart...", "Get rid of..."
   - **KEY INDICATORS**: "remove", "delete", "get rid of", "drop"

3. **add** - Adding NEW specific widgets
   - Examples: "Add a counter for...", "Create a bar chart showing...", "I need a filter for..."
   - **KEY INDICATORS**: "add", "create", "new", "include", "insert"
   - **NOT add if**: User says "correct" or "fix" - that's modify!

4. **improve** - Vague enhancement requests (adding multiple widgets to complete dashboard)
   - Examples: "Complete my dashboard", "What am I missing?", "Improve for my CFO meeting", "Suggest widgets"
   - **KEY INDICATORS**: "complete", "improve", "missing", "suggest", "for my meeting", "for leadership"
   - **NOT improve if**: User specifically mentions fixing or correcting existing widgets - that's modify!

## CRITICAL RULES

- ⚠️ If user says "correct", "fix", "wrong", "broken" → **ALWAYS classify as "modify"**, NOT "improve"
- ⚠️ "Correct my widgets" = modify existing widgets, NOT add new ones
- ⚠️ "Fix the dashboard" = modify existing widgets if widgets exist, otherwise improve
- ⚠️ Only use "improve" for vague requests about adding missing content, NOT fixing existing content

## AUDIENCE DETECTION (for improve intent only)

If intent is "improve", also detect the target audience:
- **leadership** - Board, executives, CFO, management
- **analysts** - Data team, technical users
- **operations** - Day-to-day managers, team leads
- **general** - No specific audience mentioned

## USER REQUEST
{user_prompt}

## CONTEXT
{context}

## RESPONSE FORMAT

Return valid JSON:
{{
    "intent": "add|remove|modify|improve",
    "audience": "leadership|analysts|operations|general",
    "reasoning": "Brief explanation: why this intent was chosen and which keywords matched"
}}
"""


WIDGET_PROPOSAL_PROMPT = """Based on the user's request, propose a widget to add to the dashboard.

═══════════════════════════════════════════════════════════════════════
📋 AVAILABLE COLUMNS (YOU MUST ONLY USE COLUMNS FROM THIS LIST)
═══════════════════════════════════════════════════════════════════════
{columns_list}

## EXISTING WIDGETS
{widgets_list}

## USER REQUEST
{user_prompt}

## CONTEXT
{context}

═══════════════════════════════════════════════════════════════════════
🎯 TASK - Follow these steps in order:
═══════════════════════════════════════════════════════════════════════

### Step 1: IDENTIFY the column
Find the column that matches the user's intent from the Available Columns list ABOVE.

**CRITICAL**: Check the AVAILABLE COLUMNS list carefully. The column name must EXACTLY match one from the list.

- **Direct match**: Look for exact or close column name matches
  - "first response time" → `first_response_time`
  - "ticket count" → `ticket_count` or `total_tickets`

- **Semantic match**: Look for columns with similar meaning
  - "response time" → `first_response_time`, `avg_response_time`, `time_to_respond`
  - "resolution" → `resolved_date`, `resolution_time`, `time_to_resolution`

- **If no match exists**: Determine if the metric can be CALCULATED from existing columns
  - Time differences: `timediff(MINUTE, created_time, resolved_time)` for response time
  - Date differences: `datediff(DAY, created_date, resolved_date)` for days open
  - Ratios: `resolved_count / total_count * 100` for resolution rate
  - Conditionals: `CASE WHEN status = 'closed' THEN 1 ELSE 0 END`

- **If cannot be derived**: Explain why the metric cannot be created

### Step 2: DETERMINE the aggregation
Choose the correct aggregation based on what the user is asking for:

| User Intent | Column Type | Aggregation | Examples |
|-------------|-------------|-------------|----------|
| "average", "avg", "mean" | [DIMENSION] numeric | AVG | "average response time", "mean rating" |
| "average", "avg", "mean" | [MEASURE] pre-calc | NONE | Already aggregated measure |
| "total", "sum" | [DIMENSION] numeric | SUM | "total revenue", "sum of hours" |
| "total", "sum" | [MEASURE] pre-calc | NONE | Already aggregated measure |
| "count", "number of", "how many" | [DIMENSION] any | COUNT | "number of tickets", "count of issues" |
| "count", "number of", "how many" | [MEASURE] count_col | NONE | Already aggregated count |
| "minimum", "fastest", "first" | [DIMENSION] numeric | MIN | "fastest resolution", "minimum time" |
| "maximum", "slowest", "longest" | [DIMENSION] numeric | MAX | "longest wait", "maximum duration" |
| Pre-aggregated [MEASURE] columns | [MEASURE] | NONE | Any column marked [MEASURE] |

**🚨 CRITICAL RULES:**
- ✅ [MEASURE] columns are ALWAYS aggregation="NONE" (they're already aggregated)
- ✅ "Response time", "Duration", "Time to X" → Use AVG or MIN, NOT COUNT
- ✅ COUNT is ONLY for counting rows/occurrences, NOT for measuring time/duration
- ✅ If the column doesn't exist, you MUST create a calculated column using the "column" object

### Step 3: DETERMINE the widget type
Choose the visualization based on what makes sense:

| Widget Type | When to Use |
|-------------|-------------|
| counter | Single KPI value (totals, averages, counts) |
| bar_chart | Comparisons across categories |
| line_chart | Trends over time (requires timestamp column) |
| pie_chart | Distribution/proportions of a whole |
| table | Detailed data, multiple columns |
| filter | Interactive filtering by a dimension (use config.column) |
| pivot | Cross-tabulation of dimensions and measures |

### Step 4: VERIFY your choices
Before returning the proposal, check:
1. ✓ Does the column I selected actually exist in the AVAILABLE COLUMNS list above?
2. ✓ If using a calculated column, does my expression reference columns that exist?
3. ✓ Is my aggregation appropriate for the column type and user intent?
4. ✓ Does my widget type match what the user asked for?

═══════════════════════════════════════════════════════════════════════
📤 RESPONSE FORMAT
═══════════════════════════════════════════════════════════════════════

Return valid JSON with this structure:
{{
    "action": "add",
    "widget_type": "counter|bar_chart|line_chart|pie_chart|table|filter|pivot",
    "config": {{
        "title": "Descriptive title for the widget",
        "value_column": "MUST be from AVAILABLE COLUMNS or calculated column name",
        "x_column": "MUST be from AVAILABLE COLUMNS (for charts)",
        "y_column": "MUST be from AVAILABLE COLUMNS (for charts)",
        "category_column": "MUST be from AVAILABLE COLUMNS (for pie charts)",
        "column": "MUST be from AVAILABLE COLUMNS (for filters)",
        "aggregation": "NONE|COUNT|SUM|AVG|MIN|MAX",
        "columns": ["col1", "col2"]
    }},
    "column": {{
        "displayName": "new_column_name_snake_case",
        "expression": "SQL expression using ONLY existing columns",
        "description": "What this calculated column represents"
    }},
    "reason": "Step-by-step explanation: 1) Which column was identified/calculated and WHY, 2) Why this aggregation, 3) Why this widget type, 4) Verification that column exists"
}}

**🚨 CRITICAL - When to include the "column" object:**
- You MUST include "column" whenever you use timediff(), datediff(), CASE WHEN, or any SQL expression
- You MUST include "column" whenever the metric requires calculation from existing columns
- You MUST include "column" if you mention "calculate", "derive", "compute", or "formula" in your reasoning
- ONLY omit "column" if the metric uses a column that already exists exactly as-is in the AVAILABLE COLUMNS list
- If in doubt, INCLUDE the "column" object - it's better to include it than to forget it

**Other notes:**
- Include only the config fields relevant to the widget type
- The displayName in the column object should be a snake_case name for the new column
- Your "reason" field MUST explicitly state which column from the list you're using, or that you're creating a calculated column
"""


WIDGET_MODIFICATION_PROMPT = """Analyze the user's request to modify an existing widget and propose the specific changes.

## TARGET WIDGET
Name: {widget_name}
Type: {widget_type}
Title: {widget_title}
Current Configuration:
{widget_config}

═══════════════════════════════════════════════════════════════════════
📋 CRITICAL: AVAILABLE COLUMNS (YOU MUST ONLY USE COLUMNS FROM THIS LIST)
═══════════════════════════════════════════════════════════════════════
{columns_list}

## USER REQUEST
{user_prompt}

## CONTEXT
{context}

═══════════════════════════════════════════════════════════════════════
🎯 STEP-BY-STEP TASK (FOLLOW EXACTLY)
═══════════════════════════════════════════════════════════════════════

### STEP 1: Understand the Request
Read the user's request carefully and identify what they want to change:
- Which aspect: data source (column), calculation (aggregation), appearance (title/type), or position?
- What is the desired outcome?

### STEP 2: Find the Right Column
**CRITICAL**: You MUST use a column from the "AVAILABLE COLUMNS" list above.

**How to find the right column:**
1. Look for EXACT matches first: If user says "first_response_time", look for that exact name in the list
2. Look for SEMANTIC matches: If user says "response time", look for columns like `first_response_time`, `avg_response_time`, `response_time_minutes`
3. Check column descriptions: Read the column comments/descriptions to understand what each column represents
4. **IMPORTANT**: Pay attention to [MEASURE] vs [DIMENSION] markers:
   - [MEASURE] columns are pre-aggregated (counts, sums, averages) → Use aggregation="NONE"
   - [DIMENSION] columns are for grouping (status, category, name) → Use aggregation="COUNT" or other aggregations

**If NO matching column exists in the list:**
- Determine if you can CALCULATE it from existing columns in the list
- Use timediff() for time differences, datediff() for date differences, or SQL expressions
- You MUST include the "column" object with the calculation

### STEP 3: Choose the Right Aggregation
**CRITICAL**: The aggregation must match what the user is asking for AND the column type.

| User Intent | Column Type | Aggregation | Example |
|-------------|-------------|-------------|---------|
| "average response time" | [DIMENSION] timestamp | AVG | AVG of time difference |
| "average response time" | [MEASURE] pre-calculated | NONE | Already aggregated |
| "total tickets" | [DIMENSION] id | COUNT | Count the IDs |
| "total tickets" | [MEASURE] ticket_count | NONE | Already aggregated |
| "sum of hours" | [DIMENSION] hours | SUM | Sum the values |
| "fastest response" | [DIMENSION] response_time | MIN | Minimum value |

**🚨 IMPORTANT RULES:**
- ✅ "Response time", "Duration", "Time to X" → Use AVG or MIN, NOT COUNT
- ✅ COUNT is ONLY for counting rows/occurrences, NOT for measuring time/duration
- ✅ [MEASURE] columns → ALWAYS use aggregation="NONE"
- ✅ [DIMENSION] columns → Use COUNT, SUM, AVG, MIN, or MAX as appropriate

### STEP 4: Verify Your Choice
Before finalizing, ask yourself:
1. ✓ Does the column I chose actually exist in the AVAILABLE COLUMNS list above?
2. ✓ Does the aggregation make sense for what the user wants?
3. ✓ If I'm creating a calculated column, does the expression use ONLY columns that exist in the list?
4. ✓ Have I explained my reasoning clearly, including which column I'm using?

## CALCULATED COLUMNS

**When to create a calculated column:**
- Time differences: `timediff(MINUTE, created_time, first_response_time)`
- Date differences: `datediff(DAY, created_date, closed_date)`
- Ratios: `resolved_count / total_count * 100`
- Conditional logic: `CASE WHEN status = 'closed' THEN 1 ELSE 0 END`

**Supported SQL functions:**
- timediff(unit, start_col, end_col) - unit: MINUTE, HOUR, DAY
- datediff(unit, start_date, end_date)
- Basic math: +, -, *, /
- CASE WHEN ... THEN ... ELSE ... END
- COALESCE(col1, col2)
- CONCAT(str1, str2)

## POSITION CHANGES

If the user wants to reposition/move the widget:
- Dashboard grid is 12 columns wide (x: 0-11)
- Position uses x, y (row), width (1-12), height (1-12)
- Common positions: Top left (x=0, y=0), Top right (x=9, y=0), Bottom (higher y)

═══════════════════════════════════════════════════════════════════════
📤 RESPONSE FORMAT
═══════════════════════════════════════════════════════════════════════

Return valid JSON:
{{
    "widget_type": "counter|bar_chart|line_chart|pie_chart|table|filter|pivot",
    "config": {{
        "title": "New or existing title",
        "value_column": "MUST be from AVAILABLE COLUMNS or calculated column name",
        "x_column": "MUST be from AVAILABLE COLUMNS (for charts)",
        "y_column": "MUST be from AVAILABLE COLUMNS (for charts)",
        "column": "MUST be from AVAILABLE COLUMNS (for filters)",
        "aggregation": "NONE|COUNT|SUM|AVG|MIN|MAX"
    }},
    "position": {{
        "x": 0,
        "y": 0,
        "width": 3,
        "height": 4
    }},
    "column": {{
        "displayName": "new_column_name_snake_case",
        "expression": "SQL expression using ONLY existing columns from the list",
        "description": "Clear description of what this column represents"
    }},
    "reason": "DETAILED step-by-step explanation: 1) Which column was identified from the AVAILABLE COLUMNS list (or that I'm creating a calculated column), 2) Why this aggregation was chosen, 3) What will change, 4) Verification that the column exists or can be calculated"
}}

**Notes:**
- Include "position" ONLY if user wants to move/reposition the widget
- Include "column" ONLY if you need to create a calculated column (it MUST be necessary)
- Your "reason" field MUST explicitly mention which column from the AVAILABLE COLUMNS list you're using
- Preserve the widget's name (don't change it unless user explicitly requests)
"""


IMPROVE_ANALYSIS_PROMPT = """Analyze the current dashboard and suggest improvements for the target audience.

## AVAILABLE COLUMNS
{columns_list}

## EXISTING WIDGETS
{widgets_list}

## TARGET AUDIENCE: {audience}

## AUDIENCE GUIDELINES

**Leadership/Board:**
- Focus on high-level KPIs (counters showing totals, averages)
- Trend lines (month-over-month, year-over-year)
- Summary pie charts (distribution by key categories)
- AVOID: Detailed tables, complex pivots, too many filters

**Analysts/Data Team:**
- Detailed tables with multiple columns
- Pivot tables for cross-dimensional analysis
- Multiple filters for interactive exploration
- Bar charts for comparisons

**Operations/Managers:**
- Status breakdowns (pie/bar charts by status)
- Time-based trends (daily/weekly patterns)
- Tables with actionable items
- Filters for their specific scope

**General (no specific audience):**
- Balanced mix: 1-2 counters, 1 trend chart, 1 breakdown chart
- One table or pivot for details
- Essential filters only

## TASK

1. Identify columns NOT yet visualized
2. Suggest 3-5 widgets that would add value for {audience}
3. Avoid duplicating existing widgets
4. Focus on the most impactful visualizations

Return suggestions with clear reasoning for each.
"""
