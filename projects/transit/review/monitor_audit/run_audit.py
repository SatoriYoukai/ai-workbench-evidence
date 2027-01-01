"""One command for the independent reconstruction, tie analysis and final main-output comparison."""
from scan import summarize
from inspect_runs import raw_checks,summary
from tie_year import run
from compare import compare
if __name__=="__main__":
    summarize()
    raw_checks(summary())
    run()
    compare()
