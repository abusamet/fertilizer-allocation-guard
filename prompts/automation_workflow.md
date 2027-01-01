# Automation workflow — daily dealer audit

1. Export or update three CSVs: `allocations.csv`, `sales.csv`,
   `waitlist.csv` (columns as in `examples/`).
2. Run the audit and save the JSON report:

   ```bash
   python -m fertilizer_allocation_guard audit \
     --allocations allocations.csv --sales sales.csv \
     --waitlist waitlist.csv \
     --max-kg-per-bigha 30 --max-kg-per-farmer 150 \
     --format json > report.json
   ```

3. Gate the day on critical flags:

   ```bash
   python -m fertilizer_allocation_guard audit \
     --allocations allocations.csv --sales sales.csv --strict
   # exit code 2 = critical flag found; review before opening sales
   ```

4. Feed `report.json` to an AI agent with `prompts/system_agent.md` for a
   plain-language summary, or print the Bangla summary for the shop board:

   ```bash
   python -m fertilizer_allocation_guard audit \
     --allocations allocations.csv --sales sales.csv \
     --waitlist waitlist.csv --lang bn
   ```

5. Serve the waitlist in the printed FIFO order; record each sale with a
   unique slip number so duplicate-slip detection stays meaningful.
