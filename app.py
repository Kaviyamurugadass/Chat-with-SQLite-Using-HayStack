import gradio as gr
import pandas as pd
import sqlite3
import os
import re
from typing import Dict, List, Tuple

class NLToSQLConverter:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.table_info = self._get_table_info()
        
    def _get_table_info(self) -> Dict:
        """Get information about tables and columns in the database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get table names
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = [row[0] for row in cursor.fetchall()]
            
            table_info = {}
            for table in tables:
                cursor.execute(f"PRAGMA table_info({table});")
                columns = cursor.fetchall()
                table_info[table] = {
                    'columns': [col[1] for col in columns],
                    'column_types': {col[1]: col[2] for col in columns}
                }
            
            conn.close()
            return table_info
        except Exception as e:
            print(f"Error getting table info: {e}")
            return {}
    
    def _wrap_column_name(self, column_name: str) -> str:
        """Wrap column names with spaces in square brackets"""
        if ' ' in column_name or any(char in column_name for char in ['-', '/', '(', ')']):
            return f'[{column_name}]'
        return column_name
    
    def convert_nl_to_sql(self, question: str) -> str:
        """Convert natural language question to SQL query"""
        question = question.lower().strip()
        
        # Get the main table (assuming it's the absenteeism table)
        main_table = None
        for table_name in self.table_info.keys():
            if 'absent' in table_name.lower():
                main_table = table_name
                break
        
        if not main_table:
            main_table = list(self.table_info.keys())[0] if self.table_info else "absenteeism"
        
        columns = self.table_info.get(main_table, {}).get('columns', [])
        
        # Pattern matching for different types of questions
        
        # Age group questions
        if 'age group' in question and ('highest' in question or 'most' in question):
            if 'hours' in question or 'hour' in question:
                # Find hours/duration column
                hours_col = self._find_column(['hours', 'duration', 'time'], columns)
                age_col = self._find_column(['age'], columns)
                
                if hours_col and age_col:
                    hours_col_wrapped = self._wrap_column_name(hours_col)
                    age_col_wrapped = self._wrap_column_name(age_col)
                    return f"""SELECT 
    CASE 
        WHEN {age_col_wrapped} < 25 THEN '18-24'
        WHEN {age_col_wrapped} < 35 THEN '25-34'
        WHEN {age_col_wrapped} < 45 THEN '35-44'
        WHEN {age_col_wrapped} < 55 THEN '45-54'
        ELSE '55+'
    END as age_group,
    SUM({hours_col_wrapped}) as total_hours,
    COUNT(*) as absence_count,
    AVG({hours_col_wrapped}) as avg_hours
FROM {main_table}
GROUP BY age_group
ORDER BY total_hours DESC;"""
        
        # Reason questions (since there's no department column, use reason)
        if 'department' in question or 'reason' in question or 'why' in question:
            reason_col = self._find_column(['reason'], columns)
            if reason_col:
                reason_col_wrapped = self._wrap_column_name(reason_col)
                if 'highest' in question or 'most' in question:
                    if 'hours' in question:
                        hours_col = self._find_column(['hours', 'duration', 'time'], columns)
                        if hours_col:
                            hours_col_wrapped = self._wrap_column_name(hours_col)
                            return f"SELECT {reason_col_wrapped}, SUM({hours_col_wrapped}) as total_hours FROM {main_table} GROUP BY {reason_col_wrapped} ORDER BY total_hours DESC;"
                    else:
                        return f"SELECT {reason_col_wrapped}, COUNT(*) as absence_count FROM {main_table} GROUP BY {reason_col_wrapped} ORDER BY absence_count DESC;"
        
        # Employee questions (use ID since no employee name column)
        if 'employee' in question or 'person' in question or 'who' in question:
            emp_col = self._find_column(['id', 'employee', 'emp', 'person', 'name'], columns)
            if 'highest' in question or 'most' in question:
                if emp_col:
                    emp_col_wrapped = self._wrap_column_name(emp_col)
                    hours_col = self._find_column(['hours', 'duration', 'time'], columns)
                    if hours_col:
                        hours_col_wrapped = self._wrap_column_name(hours_col)
                        return f"SELECT {emp_col_wrapped}, SUM({hours_col_wrapped}) as total_hours FROM {main_table} GROUP BY {emp_col_wrapped} ORDER BY total_hours DESC LIMIT 10;"
                    else:
                        return f"SELECT {emp_col_wrapped}, COUNT(*) as absence_count FROM {main_table} GROUP BY {emp_col_wrapped} ORDER BY absence_count DESC LIMIT 10;"
        
        # Reason questions
        if 'reason' in question or 'common' in question:
            reason_col = self._find_column(['reason', 'cause', 'type'], columns)
            if reason_col:
                reason_col_wrapped = self._wrap_column_name(reason_col)
                if 'common' in question or 'frequent' in question:
                    return f"SELECT {reason_col_wrapped}, COUNT(*) as frequency FROM {main_table} GROUP BY {reason_col_wrapped} ORDER BY frequency DESC;"
        
        # Time-based questions
        if 'month' in question or 'monthly' in question:
            month_col = self._find_column(['month'], columns)
            if month_col:
                month_col_wrapped = self._wrap_column_name(month_col)
                return f"SELECT {month_col_wrapped}, COUNT(*) as absences FROM {main_table} GROUP BY {month_col_wrapped} ORDER BY {month_col_wrapped};"
        
        if 'day' in question and 'week' in question:
            day_col = self._find_column(['day'], columns)
            if day_col:
                day_col_wrapped = self._wrap_column_name(day_col)
                return f"SELECT {day_col_wrapped}, COUNT(*) as absences FROM {main_table} GROUP BY {day_col_wrapped} ORDER BY absences DESC;"
        
        # Count questions
        if 'how many' in question or 'count' in question:
            if 'total' in question:
                return f"SELECT COUNT(*) as total_records FROM {main_table};"
        
        # Average questions
        if 'average' in question or 'avg' in question:
            if 'hours' in question:
                hours_col = self._find_column(['hours', 'duration', 'time'], columns)
                if hours_col:
                    return f"SELECT AVG({hours_col}) as average_hours FROM {main_table};"
        
        # If no pattern matches, suggest some queries
        return f"""-- I couldn't automatically convert your question to SQL. 
-- Available columns in {main_table}: {', '.join(columns)}
-- Try asking questions like:
-- "Which age group had the highest absenteeism hours?"
-- "What department has the most absences?"
-- "Who are the top 10 employees with most absence hours?"
-- "What are the most common reasons for absence?"
-- "Show monthly absence trends"

SELECT * FROM {main_table} LIMIT 5;"""
    
    def _find_column(self, keywords: List[str], columns: List[str]) -> str:
        """Find a column that matches any of the keywords"""
        for keyword in keywords:
            for col in columns:
                if keyword.lower() in col.lower():
                    return col
        return None

# Initialize the converter
nl_converter = None

def initialize_converter():
    """Initialize the NL to SQL converter"""
    global nl_converter
    if os.path.exists('absenteeism.db'):
        nl_converter = NLToSQLConverter('absenteeism.db')

def process_input(user_input, input_type):
    """Process either natural language or SQL input"""
    global nl_converter
    
    try:
        # Check if database exists
        if not os.path.exists('absenteeism.db'):
            return "Error: Database file 'absenteeism.db' not found. Please run sql_lite.py first to create the database.", ""
        
        # Initialize converter if not already done
        if nl_converter is None:
            initialize_converter()
        
        user_input = user_input.strip()
        if not user_input:
            return "Please enter a question or SQL query.", ""
        
        # Determine if input is SQL or natural language
        is_sql = user_input.upper().startswith('SELECT')
        
        if input_type == "Natural Language" and not is_sql:
            # Convert natural language to SQL
            sql_query = nl_converter.convert_nl_to_sql(user_input)
            generated_sql = sql_query
        elif input_type == "SQL" and is_sql:
            # Direct SQL input
            sql_query = user_input
            generated_sql = "Direct SQL query provided by user"
        elif input_type == "Natural Language" and is_sql:
            # User provided SQL in NL mode
            sql_query = user_input
            generated_sql = "SQL query detected in Natural Language mode"
        else:
            # NL input in SQL mode - convert it
            sql_query = nl_converter.convert_nl_to_sql(user_input)
            generated_sql = sql_query
        
        # Execute the query
        result = execute_sql_query(sql_query)
        
        return result, generated_sql
        
    except Exception as e:
        return f"Error: {str(e)}", ""

def execute_sql_query(query):
    """
    Execute a SQL SELECT query on the absenteeism database
    """
    try:
        # Check if database exists
        if not os.path.exists('absenteeism.db'):
            return "Error: Database file 'absenteeism.db' not found. Please run sql_lite.py first to create the database."
        
        # Validate query - only allow SELECT statements
        query_stripped = query.strip().upper()
        if not query_stripped.startswith('SELECT'):
            return "Error: Only SELECT queries are allowed for security reasons."
        
        # Connect to database and execute query
        conn = sqlite3.connect('absenteeism.db')
        
        # Execute query and get results
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        if df.empty:
            return "Query executed successfully but returned no results."
        
        return df
        
    except sqlite3.Error as e:
        return f"SQL Error: {str(e)}"
    except Exception as e:
        return f"Error: {str(e)}"

def get_natural_language_examples():
    """
    Returns a list of natural language example questions
    """
    return [
        "Which age group had the highest absenteeism hours?",
        "What are the most common reasons for absence?",
        "Who are the top 10 employees with most absence hours?",
        "Show me monthly absence trends",
        "What is the average absenteeism time?",
        "Which day of the week has most absences?",
        "How many total absence records are there?"
    ]

def get_sample_queries():
    """
    Returns a list of sample SQL queries for demonstration
    """
    return [
        "SELECT * FROM absenteeism LIMIT 5;",
        "SELECT AVG(Absenteeism_time_in_hours) as avg_absenteeism FROM absenteeism;",
        "SELECT ID, Absenteeism_time_in_hours FROM absenteeism ORDER BY Absenteeism_time_in_hours DESC LIMIT 1;",
        "SELECT COUNT(*) as disciplinary_failures FROM absenteeism WHERE Disciplinary_failure = 1;",
        "SELECT Reason_for_absence, SUM(Absenteeism_time_in_hours) as total_hours FROM absenteeism GROUP BY Reason_for_absence ORDER BY total_hours DESC;",
        "SELECT Month_of_absence, COUNT(*) as cases FROM absenteeism WHERE Month_of_absence > 0 GROUP BY Month_of_absence ORDER BY cases DESC;",
        "SELECT * FROM absenteeism WHERE Transportation_expense > (SELECT AVG(Transportation_expense) FROM absenteeism);"
    ]

def load_sample_query(query):
    """
    Load a sample query into the text box
    """
    return query

def load_sample_question(question):
    """
    Load a sample natural language question into the text box
    """
    return question
    """
    Get the database schema information
    """
    try:
        if not os.path.exists('absenteeism.db'):
            return "Database file not found. Please run sql_lite.py first."
            
        conn = sqlite3.connect('absenteeism.db')
        cursor = conn.cursor()
        
        # Get table info
        cursor.execute("PRAGMA table_info(absenteeism)")
        columns = cursor.fetchall()
        
        # Get sample data
        cursor.execute("SELECT * FROM absenteeism LIMIT 3")
        sample_data = cursor.fetchall()
        
        conn.close()
        
        schema_info = "📋 **Database Schema - absenteeism table:**\n\n"
        schema_info += "| Column Name | Data Type | Description |\n"
        schema_info += "|------------|-----------|-------------|\n"
        
        for col in columns:
            schema_info += f"| {col[1]} | {col[2]} | - |\n"
        
        schema_info += f"\n📊 **Total Columns:** {len(columns)}\n"
        schema_info += f"**Sample Record Count:** {len(sample_data)}\n"
        
        return schema_info
        
    except Exception as e:
        return f"Error getting schema: {str(e)}"

# Create Gradio interface
with gr.Blocks(title="AI-Powered SQL Database Query Interface - Absenteeism Data", theme=gr.themes.Soft()) as demo:
    
    # Initialize converter on startup
    initialize_converter()
    
    gr.Markdown("""
    # 🤖 AI-Powered SQL Database Query Interface for Absenteeism Data
    
    **🆕 NEW: Natural Language Support!** Ask questions in plain English or write SQL directly.
    
    This interface allows you to:
    - 💬 Ask questions in **natural language** (e.g., "Which age group has the most absences?")
    - 🔍 Write **custom SQL queries** for advanced analysis
    - 📊 View results in formatted tables with interactive features
    
    **⚠️ Security Note:** Only SELECT queries are allowed for safety.
    """)
    
    with gr.Row():
        with gr.Column(scale=2):
            # Input type selector
            input_type = gr.Radio(
                choices=["Natural Language", "SQL"],
                value="Natural Language",
                label="Input Type",
                info="Choose whether to ask in natural language or write SQL directly"
            )
            
            # Query input
            query_input = gr.Textbox(
                label="Your Question or SQL Query",
                placeholder="Ask a question like: 'Which age group has the highest absenteeism hours?' or write SQL",
                lines=4,
                value="Which age group had the highest absenteeism hours?"
            )
            
            with gr.Row():
                execute_btn = gr.Button("🚀 Execute Query", variant="primary", size="lg")
                clear_btn = gr.Button("🗑️ Clear", variant="secondary")
                schema_btn = gr.Button("📋 Show Schema", variant="secondary")
        
        with gr.Column(scale=1):
            # Dynamic examples based on input type
            with gr.Group():
                gr.Markdown("### 💡 Example Questions")
                
                # Natural Language Examples
                nl_examples = gr.Column(visible=True)
                with nl_examples:
                    nl_questions = get_natural_language_examples()
                    for i, question in enumerate(nl_questions):
                        gr.Button(
                            f"❓ {question}",
                            size="sm"
                        ).click(
                            fn=lambda q=question: q,
                            outputs=query_input
                        )
                
                # SQL Examples  
                sql_examples = gr.Column(visible=False)
                with sql_examples:
                    sample_queries = get_sample_queries()
                    for i, query in enumerate(sample_queries[:5]):
                        gr.Button(
                            f"📝 Query {i+1}: {query[:30]}..." if len(query) > 30 else f"📝 Query {i+1}",
                            size="sm"
                        ).click(
                            fn=lambda q=query: q,
                            outputs=query_input
                        )
    
    # Generated SQL section (only visible when using NL)
    generated_sql_output = gr.Code(
        label="🔧 Generated SQL Query", 
        language="sql",
        visible=True,
        interactive=False,
        lines=3
    )
    
    # Results section
    gr.Markdown("## 📊 Query Results")
    
    with gr.Row():
        results_output = gr.Dataframe(
            label="Results",
            interactive=False,
            wrap=True
        )
    
    # Information section
    with gr.Row():
        info_output = gr.Textbox(
            label="Database Schema & Information",
            lines=10,
            interactive=False,
            value="Click 'Show Schema' to view database structure or execute a query to see results."
        )
    
    # Toggle examples based on input type
    def toggle_examples(input_type):
        if input_type == "Natural Language":
            return (
                gr.update(visible=True),   # nl_examples
                gr.update(visible=False),  # sql_examples
                gr.update(visible=True, label="🔧 Generated SQL Query"),   # generated_sql_output
                "Which age group had the highest absenteeism hours?"  # query_input
            )
        else:
            return (
                gr.update(visible=False),  # nl_examples
                gr.update(visible=True),   # sql_examples
                gr.update(visible=False),  # generated_sql_output
                "SELECT * FROM absenteeism LIMIT 5;"  # query_input
            )
    
    input_type.change(
        fn=toggle_examples,
        inputs=input_type,
        outputs=[nl_examples, sql_examples, generated_sql_output, query_input]
    )
    
    # Sample questions section
    gr.Markdown("""
    ## 🎯 What You Can Ask
    
    **💬 Natural Language Examples:**
    - "Which age group had the highest absenteeism hours?"
    - "What are the most common reasons for absence?"
    - "Who are the top 10 employees with most absence hours?"
    - "Show me monthly absence trends"
    - "What is the average absenteeism time?"
    - "Which day of the week has most absences?"
    
    **🔍 SQL Query Examples:**
    - Complex joins and subqueries
    - Statistical analysis with GROUP BY
    - Time-series analysis by month/day
    - Employee performance comparisons
    - Custom filtering and sorting
    """)
    
    # Main execution function
    def execute_main_query(user_input, input_type):
        result, generated_sql = process_input(user_input, input_type)
        
        # Show generated SQL only for natural language inputs
        if input_type == "Natural Language" and generated_sql and not generated_sql.startswith("Error"):
            return result, generated_sql
        else:
            return result, ""
    
    # Event handlers
    execute_btn.click(
        fn=execute_main_query,
        inputs=[query_input, input_type],
        outputs=[results_output, generated_sql_output]
    )
    
    clear_btn.click(
        fn=lambda: "",
        outputs=query_input
    )
    
    def get_database_schema():
        """
        Get the database schema information
        """
        try:
            if not os.path.exists('absenteeism.db'):
                return "Database file not found. Please run sql_lite.py first."
                
            conn = sqlite3.connect('absenteeism.db')
            cursor = conn.cursor()
            
            # Get table info
            cursor.execute("PRAGMA table_info(absenteeism)")
            columns = cursor.fetchall()
            
            # Get sample data
            cursor.execute("SELECT * FROM absenteeism LIMIT 3")
            sample_data = cursor.fetchall()
            
            conn.close()
            
            schema_info = "📋 **Database Schema - absenteeism table:**\n\n"
            schema_info += "| Column Name | Data Type | Description |\n"
            schema_info += "|------------|-----------|-------------|\n"
            
            for col in columns:
                schema_info += f"| {col[1]} | {col[2]} | - |\n"
            
            schema_info += f"\n📊 **Total Columns:** {len(columns)}\n"
            schema_info += f"**Sample Record Count:** {len(sample_data)}\n"
            
            return schema_info
            
        except Exception as e:
            return f"Error getting schema: {str(e)}"

    schema_btn.click(
        fn=get_database_schema,
        outputs=info_output
    )

# Launch the application
if __name__ == "__main__":
    print("🚀 Starting AI-Powered SQL Database Query Interface...")
    print("🤖 NEW: Natural Language to SQL conversion enabled!")
    print("📁 Make sure 'absenteeism.db' exists in the current directory")
    print("🔧 If not, run 'python sql_lite.py' first to create the database")
    print("💬 You can now ask questions in plain English!")
    
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        debug=True
    )