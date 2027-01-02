"""Builds the four stages of Hitachi's SHC 5.0 Release 26 that gibletto/shc-5r26-decomp-sf3 has in C, with MinGW.

  python tools/shcbuild.py CLONE OUT [STAGE...]        CLONE: that repository, after its own tools/setup.py

That project builds with Visual C++ and is only read here: the work is done in OUT/work, and OUT/bin gets a whole
SHC with the four rebuilt stages. Its settings (SF3.md there) come from the environment. See README.md.
"""
import re,shutil,subprocess,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
CC='i686-w64-mingw32-gcc'
FL=['-c','-w','-O0','-std=gnu89','-fcommon','-fno-strict-aliasing','-fwrapv','-fno-builtin','-mno-ms-bitfields','-DSHC_REBUILD_UPDATED=1','-DSHC_REBUILD_DIAG=1','-fno-stack-protector','-mno-sse','-fno-omit-frame-pointer']
# Settings of our own for an SHC older than 5.0; each is off unless set. (stage, file, text, instead of it)
OLD=[
    # GEN_OLD_INDEX: a table's address isn't put into r0 to read by @(r0,index): 1 a symbol's, 2 a number (a load), 4 a number (a store);
    # 8: where p->table[3] is too far away for @(disp,rN), its address is added up, not p->member's: that goes through r0 as in 5.0
    ('shcgen','fold_large_displacement_into_r0_index','  sVar1 = classify_address_operand(left);','  if (old_setting("GEN_OLD_INDEX") & 8) return 0;\n  sVar1 = classify_address_operand(left);'),
    # 32: where a value goes from memory to memory, and the address it goes to has to be added up (out of reach, or with an index), the add of
    # a pointer kept on the stack stays an instruction of its own: `f->at[2] = hit[2]`. shcpep joins the two, but not at the end of a block
    ('shcgen','fold_address_add','// entry: ',"""static int stands_for_itself(gen_node *read, gen_node *pointer) {
  gen_node *to = read->parent;
  int at = 0;
  if (!to || to->op != IL_ASSIGN || to->child == read || pointer->op != IL_ID) return 0;
  if ((pointer->desc->value.type & 0x1f) != 8 || pointer->desc->value.base != 'l') return 0;
  if (to->child->op != IL_ASTER) return 0;
  for (to = to->child->child; to; to = to->child) {
    if (to->op == IL_QUALIFY) at += to->val2;
    else if (to->op == IL_ADD && to->child->next->op == IL_CONST) at += to->child->next->val;
    else if (to->op == IL_ADD) return 1;
    else if (to->op != IL_CAST) break;
  }
  return at < 0 || at > 60;
}
// entry: """),
    ('shcgen','fold_address_add_sub','displacement_ok_for_dereference(node,fold_flags & 4);','displacement_ok_for_dereference(node,old_setting("GEN_OLD_INDEX") & 16 ? 0 : fold_flags & 4);'),
    ('shcgen','fold_address_add','    if (MEM_INDEX_PLAIN(node,left,right,left_class)) {','    if (left_class == 7 && right_class == 1 && (old_setting("GEN_OLD_INDEX") & 1)) return 0;\n    if (MEM_INDEX_PLAIN(node,left,right,left_class)) {'),
    ('shcgen','fold_address_add','    if (MEM_INDEX_PLAIN(node,left,right,right_class)) {','    if (right_class == 7 && left_class == 1 && (old_setting("GEN_OLD_INDEX") & 1)) return 0;\n    if (MEM_INDEX_PLAIN(node,left,right,right_class)) {'),
    ('shcgen','fold_address_add','  STORE_INDEX_TRACE(node,left,right,left_class,right_class,','    if (pgVar9->op == IL_ASTER) {\n      int number = left_class == 3 || right_class == 3 ? (left_class == 3 ? peVar7 : peVar6)->disp : 0;\n      if ((left_class == 1 || right_class == 1) && (left_class == 7 || right_class == 7) && (old_setting("GEN_OLD_INDEX") & 1)) return 0;\n      if ((left_class == 8 || right_class == 8) && (left_class == 1 || right_class == 1 || number != (short)number) && (old_setting("GEN_OLD_INDEX") & 128)) return 0;\n      if ((left_class == 7 || right_class == 7) && number != (short)number && (old_setting("GEN_OLD_INDEX") & (pgVar9->parent && pgVar9->parent->op == IL_ASSIGN && pgVar9->parent->child == pgVar9 ? 4 : 2))) return 0;\n\n      if (old_setting("GEN_OLD_INDEX") & 64 && pgVar9->parent && (pgVar9->parent->op == IL_ASSIGN || pgVar9->parent->op >= IL_A_ADD && pgVar9->parent->op <= IL_A_OR) && pgVar9->parent->child == pgVar9 && (left_class == 3 || right_class == 3)) {\n        gen_node *start = left_class == 3 ? right : left;\n        while (start->op == IL_ASTER && (start->type & 0xe0) == 0x80 && start->child) start = start->child;\n        if ((start->type & 0xe0) != 0x80 && (start->type & 0xe0) != 0x60 && (start->op == IL_ASTER || start->op == IL_QUALIFY || start->op == IL_ID && start->lreg == 0)) return 0;\n      }\n      if (old_setting("GEN_OLD_INDEX") & 32 && stands_for_itself(pgVar9, left_class == 3 ? right : left)) return 0;\n    }\n  STORE_INDEX_TRACE(node,left,right,left_class,right_class,'),
    # GEN_OLD_RANK=1: a scratch register that still holds a known value is as good as an empty one; 2: r1 comes after r2 and r3;
    # 4: the register chosen last is as good as any; 8: so are those of the last operator
    ('shcgen','rank_register_choice',"""  if (((contents[reg_id].flags & 0x40) != 0) || (contents[reg_id].value != 0)) {
    rank = 4;
  }
""","""  if ((((contents[reg_id].flags & 0x40) != 0) || (contents[reg_id].value != 0)) && (!(old_setting("GEN_OLD_RANK") & 1) || old_setting("GEN_OLD_RANK") & 128 && contents[reg_id].value < 0 && !(contents[reg_id].flags & 0x40))) {
    rank = 4;
  }
  if ((reg == 1) && (old_setting("GEN_OLD_RANK") & 2)) {
    return 5;
  }
"""),
    # ASM_OLD_KEEP, a block that is otherwise left as it is: 1: only from its first comparison or shift on; 2: from its last; 4: a shift counts
    # although ASM_OLD_SHIFTS took its T bit away. What is before that is scheduled
    # ASM_OLD_ISSUE 262144: adding to r15 is an access to memory
    # ASM_OLD_ISSUE, the scheduler's choice of the next instruction: 1: it does not wait for a loaded register; 2: at an
    # address divisible by 4 anything may come, not only an access to memory; 4: the comparison before a conditional
    # branch stays last; 8: after each instruction the search starts again from the first one;
    # 16: a load from the literal pool is an access to memory like any other, and stays behind a store;
    # 32: a block that runs into a label keeps its order; 64: so does one that ends in jmp; 128: and one with stc or ldc; 256: and one that ends in bra;
    # 512: all do
    ('shcgen','rank_register_choice',"if (g_last_chosen_reg == reg_id) {","if (g_last_chosen_reg == reg_id && !(old_setting(\"GEN_OLD_RANK\") & 4)) {"),
    ('shcgen','rank_register_choice',"((bit & (int)g_avoid_reg_mask) != 0)) {","((bit & (int)g_avoid_reg_mask) != 0) && !(old_setting(\"GEN_OLD_RANK\") & 8)) {"),
    # GEN_OLD_RANK 256: what is stored to memory comes after the register its address was in, for the value on its way there; 512: any value
    ('shcgen','rank_register_choice',"!(old_setting(\"GEN_OLD_RANK\") & 8)) {","!(old_setting(\"GEN_OLD_RANK\") & 8) || contents != g_fpr_contents && (bit & old_avoid)) {"),
    ('shcgen','choose_move_entry_register','LAB_004286ba:\n',"  if (old_index_at && old_index_at == node && op == 0xc00) {\n    if (reg == 0xffff && found == 1 && !(avoid_mask & 8) && (src->type & 0x1f) == 8 && src->disp) { reg = 3; g_last_chosen_reg = 3; }\n    old_index_at = 0;\n  }\nLAB_004286ba:\n"),
    ('shcgen','choose_move_entry_register','// entry: ','extern gen_node *old_index_at;\n// entry: '),
    # 2048: an index that is a member out of reach, `t->list[t->which]->kind`, and whose sum goes to r0, isn't read into r3, where its address is made
    ('shcgen','rank_register_choice',"// entry: ","unsigned old_avoid;\n// entry: "),
    ('shcgen','assign_template_slot_registers',"// entry: ","extern unsigned old_avoid;\ngen_node *old_index_at;\nstatic int from_table(gen_node *n) {\n  while (n && (n->op == IL_ASTER || n->op == IL_QUALIFY || n->op == IL_CAST || n->op == IL_AMPER)) n = n->child;\n  return n && n->op == IL_ADD && (n->desc->value.type & 0x1f) == 1;\n}\nstatic int old_index(gen_node *n) {\n  gen_node *r, *up;\n  if (!(old_setting(\"GEN_OLD_RANK\") & 2048) || !n || n->op != IL_CAST || !(r = n->child) || (r->desc->value.type & 0x1f) != 8) return 0;\n  n = n->parent;\n  if (!n || n->op != IL_SL && n->op != IL_MUL || !(r = n->child->next) || r->op != IL_CONST || (r->val & r->val - 1)) return 0;\n  for (up = n->parent; up && up->op == IL_CAST; up = up->parent) ;\n  return up && up->op == IL_ADD && up->parent && up->parent->op == IL_ASTER && (up->desc->pref_regs & 1);\n}\nstatic unsigned old_source(gen_node *n) {\n  gen_node *r; int k;\n  if (old_index(n)) { old_index_at = n; return 8; }\n  if (n && n->op == IL_MUL && old_setting(\"GEN_OLD_RANK\") & 1024 && (r = n->child) && r->next && r->next->op == IL_CONST && (r->next->val & r->next->val - 1) && !from_table(r)) goto have;\n  if (n == 0 || n->op != IL_ASSIGN && !(old_setting(\"GEN_OLD_RANK\") & 512) || !(r = n->child) || !(r = r->next)) return 0;\n  if (r->op == IL_ASSIGN && old_setting(\"GEN_OLD_VALUE\") & 16) return 0;\n have:\n  k = r->desc->value.type & 0x1f;\n  return k != 1 && k != 7 && k != 0xd && k ? ea_register_mask(&r->desc->value) & 0xe : 0;\n}\n// entry: "),
    ('shcgen','assign_template_slot_registers',"            (*(unsigned short *)((char *)&local_2c + 0)) =\n                 choose_general_register(","            old_avoid = old_setting(\"GEN_OLD_RANK\") & 2816 ? old_source(node) : 0;\n            (*(unsigned short *)((char *)&local_2c + 0)) =\n                 choose_general_register("),
    # 1024: nor does what is multiplied by a number that isn't a power of two: `mov.l @(16,r14),r2 / mov.l @(24,r2),r3 / mov r3,r2 / shll r3 / add r2,r3`
    ('shcgen','assign_template_slot_registers',"      if ((uVar2 & 0x2000) != 0) {\n","      if ((uVar2 & 0x2000) != 0 && !(old_setting(\"GEN_OLD_RANK\") & 1024 && node->op == IL_MUL && iVar7 == 0 && left_opnd && right_opnd && right_opnd->op == IL_CONST && (right_opnd->val & right_opnd->val - 1) && ((left_opnd->desc->value.type & 0x1f) == 2 || (left_opnd->desc->value.type & 0x1f) == 8) && !from_table(left_opnd))) {\n"),
    ('shcgen','assign_template_slot_registers',"            if (gen_last_idx_keep(node,","            old_avoid = 0;\n            if (gen_last_idx_keep(node,"),
    ('shcasm','can_schedule_pipeline_entry_now',"""  uint uVar1;
  
""","""  uint uVar1;
  int old = old_setting("ASM_OLD_ISSUE");
  short g_offset = g_pipeline_code_offset ^ (old & 1024 ? 2 : 0);
  
#define g_pipeline_code_offset g_offset
  if (old & 1) {
    g_pipeline_load_result_regs[0] = g_pipeline_load_result_regs[1] = 0;
  }
"""),
    ('shcasm','can_schedule_pipeline_entry_now',"uses_memory == 0)))))) {","uses_memory == 0 && !(old & 2))))))) {"),
    # ASM_OLD_RESULT 32: where the address isn't a multiple of 4, an access to memory may come after all if everything else that is ready uses
    # what the last instruction put in a register, and the access doesn't; 64: but not behind another access to memory
    # 128: or what the one before it did. What the access waits for must be longer ago than what each of the others does
    ('shcasm','can_schedule_pipeline_entry_now',"""    return 0;
  }
  return 1;
}""","""    return old_turn(index, 0);
  }
  return old_turn(index, 1);
}"""),
    ('shcasm','can_schedule_pipeline_entry_now',"""// entry: 00416200""","""#include "ready_wave.h"
unsigned asm_last_set, asm_last_used, asm_before_set, asm_before_used;
static int uses_last(int k) {       /* 1: what the last instruction set; 2: what the one before it did; 3: neither */
  unsigned regs = g_pipeline_window[k].setreg[0] | g_pipeline_window[k].refreg[0];
  if (old_setting("ASM_OLD_RESULT") & 512 && asm_last_set && asm_last_used & g_pipeline_window[k].setreg[0] && !pipeline_entry_uses_memory_stage(k)) return 1;     /* free only now that the last one has read it */
  return asm_last_set & regs ? 1 : asm_before_set & regs ? 2 : 3;
}
static int comes_first(int k, int others) {      /* no constant, no r15 changed; and waiting for nothing so late, nor for a register to be read */
  ea *from = g_pipeline_window[k].rec.ea1;
  return pipeline_entry_uses_memory_stage(k) && g_pipeline_window[k].rec.op != OP_ADD && !(from && ((from->type & 0x1f) == 9 || (from->type & 0x1f) == 10)) &&
         uses_last(k) > others && !(asm_last_used & g_pipeline_window[k].setreg[0]) && (others < 2 || !(asm_before_used & g_pipeline_window[k].setreg[0]));
}
static int old_turn(int index, int may) {
  int k, n, others = 0, memory = 0, old = old_setting("ASM_OLD_ISSUE");
  if (!(old_setting("ASM_OLD_RESULT") & 32) || !((g_pipeline_code_offset ^ (old & 1024 ? 2 : 0)) & 3)) return may;
  for (n = 0; n < READY_WAVE_COUNT((short)g_pipeline_window_last_index); n++)
    if (k = READY_WAVE_INDEX(n), g_pipeline_window[k].count == 0 && g_pipeline_window[k].next == -1 && g_pipeline_window[k].rec.op != OP_DUMMY_00) {
      psd_op op = g_pipeline_window[k].rec.op;
      if (OP_BEND < op && op < OP_DUMMY_1C || op == OP_FLABEL || op == OP_CLABEL || op == OP_DLABEL || op == OP_C_JMP || op == OP_B_ASM) return may;
      if (pipeline_entry_uses_memory_stage(k)) memory = 1;
      else if (uses_last(k) == 3) return may;
      else if (uses_last(k) > others) others = uses_last(k);
    }
  if (!others || !memory) return may;
  for (n = 0, memory = 0; n < READY_WAVE_COUNT((short)g_pipeline_window_last_index); n++)
    if (k = READY_WAVE_INDEX(n), g_pipeline_window[k].count == 0 && g_pipeline_window[k].next == -1 && g_pipeline_window[k].rec.op != OP_DUMMY_00) memory |= comes_first(k, others);
  return memory ? comes_first(index, others) : may;
}
// entry: 00416200"""),
    ('shcasm','compute_pipeline_operand_masks',"if ((((cur_entry->rec).ea1)->type & 0x1f) == 10) {",'if ((((cur_entry->rec).ea1)->type & 0x1f) == 10 && !(old_setting("ASM_OLD_ISSUE") & 16)) {'),
    ('shcasm','build_pipeline_dependency_graph',"""    }
  }
  return;
#undef to_ix""","""    }
  }
  {
    int old = old_setting("ASM_OLD_ISSUE"), last = (short)g_pipeline_window_last_index, k, keep = 0;
    psd_op op = g_pipeline_window[last].rec.op;
    if (op == OP_JMP) keep = old & 64;
    else if (last < (old_setting("ASM_OLD_WINDOW") ? old_setting("ASM_OLD_WINDOW") : 32) - 1 && op != OP_BRA && op != OP_BT && op != OP_BF && op != OP_BSR && op != OP_BT_S && op != OP_BF_S && op != OP_BSRF &&
             op != OP_BRAF && op != OP_JSR && op != OP_RTS && op != OP_RTE && op != OP_TRAPA && op != OP_B_ASM && op != OP_C_JMP) keep = old & 32;
    /* ASM_OLD_STC: what comes after the last of them (1), and before the first (2), may still change places */
    if (old & 128) for (k = 0; k <= last; k++) if (g_pipeline_window[k].rec.op == OP_STC || g_pipeline_window[k].rec.op == OP_LDC) {
      int after = k, stc = old_setting("ASM_OLD_STC"), q;
      for (q = k; q <= last; q++) if (g_pipeline_window[q].rec.op == OP_STC || g_pipeline_window[q].rec.op == OP_LDC) after = q;
      if (!stc) { keep = 1; break; }
      if (!(stc & 1)) after = last; if (!(stc & 2)) k = 0;
      for (q = k; q < after; q++) add_pipeline_dependency_edge(q, q + 1);
      for (q = 0; q < k; q++) add_pipeline_dependency_edge(q, k);
      for (q = after + 1; q <= last; q++) add_pipeline_dependency_edge(after, q);
      break;
    }
    int whole = keep || old & 512;
    if (op == OP_BRA && old & 256 || old & 512) keep = 1;
    if (keep && !whole && old_setting("ASM_OLD_KEEP")) {
      int bra = old_setting("ASM_OLD_KEEP"), first = -1, final = -1;
      for (k = 0; k < last; k++) if (g_pipeline_window[k].setreg[1] & g_register_bit_masks[0] || bra & 4 && (g_pipeline_window[k].rec.op == OP_SHAR || g_pipeline_window[k].rec.op == OP_SHLR || g_pipeline_window[k].rec.op == OP_SHLL || g_pipeline_window[k].rec.op == OP_SHAL)) { if (first < 0) first = k; final = k; }
      if (bra & 1 && first >= 0) for (k = first; k < last; k++) { int q; for (q = 0; q < k; q++) if (q == k - 1 || k == first) add_pipeline_dependency_edge(q, k); }
      if (bra & 2 && final >= 0) for (k = final; k < last; k++) { int q; for (q = 0; q < k; q++) if (q == k - 1 || k == final) add_pipeline_dependency_edge(q, k); }
      if (first >= 0) keep = 0;
    }
    if (keep) for (k = 0; k < last; k++) add_pipeline_dependency_edge(k, k + 1);
  }
  return;
#undef to_ix"""),
    ('shcasm','mark_pipeline_tail_barrier',"""    g_pipeline_window[last_index].flags = g_pipeline_window[last_index].flags | 0x4000;
""","""    g_pipeline_window[last_index].flags = g_pipeline_window[last_index].flags | 0x4000;
    if ((old_setting("ASM_OLD_ISSUE") & 4) && (last_op == OP_BT || last_op == OP_BF || last_op == OP_BT_S || last_op == OP_BF_S)) {
      psd_op cmp = g_pipeline_window[last_index - 1].rec.op;
      if (cmp == OP_TST || (OP_CMP_EQ <= cmp && cmp <= OP_CMP_STR) || cmp == OP_DT && (old_setting("ASM_OLD_ISSUE") & 131072)) {
        g_pipeline_window[last_index - 1].setreg[0] = 0xffffffff;
        g_pipeline_window[last_index - 1].setreg[1] = 0xffffffff;
        g_pipeline_window[last_index - 1].flags = g_pipeline_window[last_index - 1].flags | 0x4000;
      }
    }
"""),
    ('shcasm','schedule_pipeline_window',"""          commit_scheduled_pipeline_entry(i);
        }
""","""          commit_scheduled_pipeline_entry(i);
          if (old_setting("ASM_OLD_ISSUE") & 8) position = -1;
        }
"""),
    # GEN_OLD_LEFT, operators with both sides in memory: the left side is loaded first and gets the first register.
    # 1: == != < <= > >=; 2: + (not -); 4: *; 8: & | ^; 16: << by a variable; 32: both copies are noted as known, not only the first; 64: -;
    # 128: a product goes to the register of its left side; 256: and the right side stays known; 512: see below
    ('shcgen','generate_operator_by_template','// entry: 00422180',"""static void left_first(unsigned a, int both) {
  tmpl_header *t = (tmpl_header *)SD(a); tmpl_entry *e = t->entries; unsigned short k; int i;
  k = e[0].opnd[0]; e[0].opnd[0] = e[1].opnd[0]; e[1].opnd[0] = k;
  for (e += 2; e->op != 0xff00; e++)
    for (i = 0; i < 2; i++) e->opnd[i] = e->opnd[i] == 0x5e ? 0x5f : e->opnd[i] == 0x5f ? 0x5e : e->opnd[i];
  t->reg_spec[0] = t->reg_spec[0] & ~0x80 | 0x40; t->reg_spec2[0] = t->reg_spec2[0] & ~0x80 | 0x40;
  if (t->result == 4) { t->result = 3; t->opnd_spec_left = 0; t->opnd_spec_right = 4; }
  else { t->opnd_spec_left = 3; t->opnd_spec_right = both ? 4 : 0; }
}
static void old_templates(void) {
  static int done; int v = old_setting("GEN_OLD_LEFT"), b = v & 32;
  if (done++) return;
  if (v & 1) { left_first(0x457bb0, b); left_first(0x4580f0, b); }
  if (v & 2) left_first(0x44d220, b);
  if (v & 4) left_first(0x44dde8, b);
  if (v & 8) left_first(0x450058, b);
  if (v & 16) left_first(0x44f5a8, b);
  if (v & 64) left_first(0x44d8a0, b);
  if (v & 128) {    /* a product goes to the register of the left side, not to one of its own */
    tmpl_header *t = (tmpl_header *)SD(0x44dde8); int right = v & 256 ? 4 : 0;
    t->reg_spec[2] = 0; t->entries[3].opnd[1] = 0x5e; t->result = 3; t->opnd_spec_left = 0; t->opnd_spec_right = right;
  }
}
// entry: 00422180"""),
    ('shcgen','generate_operator_by_template',"  left_target_reg = -1;\n  right_target_reg = -1;","  old_templates();\n  left_target_reg = -1;\n  right_target_reg = -1;"),
    # GEN_OLD_COPY, copying a struct: 1: longs always by _quick_mvn, there are no _quick_odd_mvn and _quick_evn_mvn; 2: never written out
    ('shcgen','select_copy_routine',"    if (node->val < 0x41) {","    if (node->val < 0x41 && !(old_setting(\"GEN_OLD_COPY\") & 1)) {"),
    ('shcgen','select_aggregate_assign_template',"  if (g_request->switch_density_rule == 0) goto LAB_004318fd;","  if (g_request->switch_density_rule == 0 || old_setting(\"GEN_OLD_COPY\") & 2) goto LAB_004318fd;"),
    ('shcgen','select_move_template',"  if (g_request->switch_density_rule == 0) goto LAB_0042e6ce;","  if (g_request->switch_density_rule == 0 || old_setting(\"GEN_OLD_COPY\") & 2) goto LAB_0042e6ce;"),
    # GEN_OLD_PICK, choices of a register: 1: a value to be tested goes to r0, even if r0 was chosen last; 2: the address of a
    # routine to call goes to r3, even if r3 was chosen last
    ('shcgen','assign_condition_value_registers',"      uVar4 = reg_bits;\n      excluded_mask = result_reg_exclusion_mask(node);\n      regtrace","      uVar4 = reg_bits | old_setting(\"GEN_OLD_PICK\") & 1;\n      excluded_mask = result_reg_exclusion_mask(node);\n      regtrace"),
    ('shcgen','choose_call_registers',"    reg = choose_general_register(1,0,'\\0');\n    arg_list->desc->regs_2c[0] = (char)reg;","    { char last = g_last_chosen_reg;\n    if (old_setting(\"GEN_OLD_PICK\") & 2) g_last_chosen_reg = -1;\n    reg = choose_general_register(1,0,'\\0');\n    if (old_setting(\"GEN_OLD_PICK\") & 32) g_last_chosen_reg = last; }\n    arg_list->desc->regs_2c[0] = (char)reg;"),
    # 4: a variable is loaded through the register it is loaded to; 128: r4 to r14 too
    ('shcgen','choose_move_entry_register',"      uVar2 = ea_register_mask(dst);\n      reg = choose_general_register(avoid_mask | (ushort)uVar2,reg,(char)reg);","      uVar2 = ea_register_mask(dst);\n      if (old_setting(\"GEN_OLD_PICK\") & 4 && (dst->type & 0x1f) == 1 && dst->base >= 0 && dst->base < 15 && (old_setting(\"GEN_OLD_PICK\") & 128 || !(excluded & 1 << dst->base))) reg = dst->base;\n      else { char last = g_last_chosen_reg;\n        if (old_setting(\"GEN_OLD_LAST\") & 4) g_last_chosen_reg = -1;\n        reg = choose_general_register(avoid_mask | (ushort)uVar2,reg,(char)reg);\n        if (old_setting(\"GEN_OLD_LAST\") & 8) g_last_chosen_reg = last; }"),
    # PEP_OLD_JUMP, what is not done to jumps: 1: sent on where their target only jumps; 2: that for bt and bf only; 4: bt over a bra
    # turned into one bf; 8: a jump to what follows dropped; 16: a block moved to behind the jump to it.
    # 1024 is done, against 1: jumps to a label with only a jump behind it are sent on when that jump is read; 8192: also in a switch,
    # where the label is the end of another switch in it
    # PEP_OLD_SLOT, 4: what is stored by the register gbr is not put behind a jump
    ('shcpep','select_delay_slot_record',"    if ((((selected == '\\x01') && (op = cand->op, op != OP_NON_A0)) && (op != OP_NON_30)) &&","    if ((old_setting(\"PEP_OLD_SLOT\") & 4) && cand->ea2 && ((cand->ea2->type & 0x1f) == 0xb || (cand->ea2->type & 0x1f) == 0xc)) selected = '\\0';\n    if ((((selected == '\\x01') && (op = cand->op, op != OP_NON_A0)) && (op != OP_NON_30)) &&"),
    ('shcpep','rewrite_branch_target_chains','  prev_block = (code_node *)0x0;\n  if (((byte)g_stage','  if (old_setting("PEP_OLD_JUMP") & 512 && send_case_on(rec)) goto old_send_on;\n  if (old_setting("PEP_OLD_JUMP") & 1024 && sends_earlier_on(rec)) goto old_send_on;\n  if (old_setting("PEP_OLD_JUMP") & 1 || old_setting("PEP_OLD_JUMP") & 2 && rec && (rec->op == OP_JUMPT || rec->op == OP_JUMPF)) return 0;\n old_send_on:\n  prev_block = (code_node *)0x0;\n  if (((byte)g_stage'),
    # 512: but a switch's comparison is sent on, where the case before runs into the one that only jumps
    ("shcpep","rewrite_branch_target_chains","int __cdecl rewrite_branch_target_chains(psd *rec)","""static symbol *label_of(short number) { symbol *y; for (y = g_symbol_hash[number % 0x3fd]; y && y->number != number; y = y->hash_next); return y; }
static int send_case_on(psd *rec)
{
  code_node *b, *before = 0, *first = 0; psd *p, *last; symbol *y; short to;
  if (!rec || !rec->ea1 || !rec->ea1->labels || !(to = rec->ea1->labels->labno1)) return 0;
  if (rec->op == OP_JUMPT) {        /* the comparisons stand behind the cases */
    for (b = g_current_node_list; b && b != g_current_block; b = b->next_block) if (b->labno == to) { y = label_of(to); return y && y->savelab; }
    return 0;
  }
  if (rec->op != OP_JUMP) return 0;
  for (p = find_previous_psd_record(g_current_block, rec); p; p = find_previous_psd_record(g_current_block, p))
    if (p->op != OP_LABEL && p->op != OP_CLABEL && p->op != OP_DLABEL && p->op != OP_LINE) return 0;
  for (b = g_current_node_list; b && b != g_current_block; b = b->next_block) if (block_has_code_records(b)) { before = b; first = 0; } else if (!first) first = b;
  if (!b || !before || !(last = find_block_final_record(before)) || last->op == OP_JUMP || last->op == OP_RETURN) return 0;
  for (b = first ? first : g_current_block; b; b = b->next_block) {
    if (b->labno && b->labno != to && (y = label_of(b->labno)) && !y->savelab) y->savelab = to;
    if (b == g_current_block) break;
  }
  return 0;
}
/* a bt or bf reaches 256 bytes: not where the jump goes back further than that */
static int send_conditional(psd *rec)
{
  code_node *b, *n; int i, at = 0, size = 0; short to;
  if (!(old_setting("PEP_OLD_JUMP") & 1024) || !rec->ea1 || !rec->ea1->labels) return 1;
  to = rec->ea1->labels->labno1;
  for (b = g_current_node_list; b; b = b->next_block) {
    if (b->labno == to) at = 1;
    if (at) for (n = b; n; n = n->next) for (i = 0; i < 15; i++) if (n->psd[i].op != OP_DUMMY && n->psd[i].op != OP_LINE) size += compute_record_code_size(&n->psd[i]);
  }
  return size < 256;
}
/* between the marks of a switch */
static int in_switch(void)
{
  code_node *b, *n; int i, d = 0;
  for (b = g_current_node_list; b && b != g_current_block; b = b->next_block)
    for (n = b; n; n = n->next) for (i = 0; i < 15; i++) d += n->psd[i].op == OP_SWBGN ? 1 : n->psd[i].op == OP_SWEND ? -1 : 0;
  for (n = g_current_block; n; n = n->next) for (i = 0; i < 15; i++) d += n->psd[i].op == OP_SWBGN ? 1 : n->psd[i].op == OP_SWEND ? -1 : 0;
  return d > 0;
}
/* bt L / bra D / nop / L: */
static int behind_bare_jump(void)
{
  code_node *b, *n, *before = 0, *test = 0; int i; psd *last;
  for (b = g_current_node_list; b && b != g_current_block; b = b->next_block) if (block_has_code_records(b)) { test = before; before = b; }
  if (!test || !test->target_labno || !(last = find_block_final_record(test)) || last->op != OP_JUMPT && last->op != OP_JUMPF) return 0;
  for (b = g_current_node_list; b && b != g_current_block; b = b->next_block) if (b->labno == test->target_labno && block_has_code_records(b)) return 0;
  for (n = before; n; n = n->next) for (i = 0; i < 15; i++) {
    psd_op op = n->psd[i].op;
    if (op != OP_DUMMY && op != OP_LINE && op != OP_LABEL && op != OP_JUMP) return 0;
  }
  return 1;
}
/* what stands before is the comparisons of a switch: it is its breaks that lead here */
static int behind_switch(void)
{
  code_node *b, *n; int i, seen = 0, end; psd *last;
  for (b = g_current_node_list; b && b != g_current_block; b = b->next_block) {
    for (end = 0, n = b; n; n = n->next) for (i = 0; i < 15; i++) end |= n->psd[i].op == OP_SWEND;
    if (end) seen = 1;
    else if (block_has_code_records(b) && (!(last = find_block_final_record(b)) || last->op != OP_JUMPT)) seen = 0;
  }
  return seen;
}
/* 1024: a jump alone behind its label, read just now: those that go to the label go where it goes */
static int sends_earlier_on(psd *rec)
{
  psd *l;
  if (!rec || rec->op != OP_JUMP || g_tail_merge_in_list || !(l = find_previous_psd_record(g_current_block, rec)) || l->op != OP_LABEL) return 0;
  return (!in_switch() || old_setting("PEP_OLD_JUMP") & 8192 && behind_switch()) && !behind_bare_jump();
}
int __cdecl rewrite_branch_target_chains(psd *rec)"""),
    ('shcpep','rewrite_branch_target_chains','((op = final_rec->op, op == OP_JUMP || (op == OP_JUMPT)) || (op == OP_JUMPF))','((op = final_rec->op, op == OP_JUMP || (op == OP_JUMPT && send_conditional(rec))) || (op == OP_JUMPF && send_conditional(rec)))'),
    ('shcpep','optimize_flow_graph','if (block->preds != (flow_edge *)0x0 && ','if (block->preds != (flow_edge *)0x0 && !goes_to_kept(block) && !old_kept_break(block) && '),
    ('shcpep','optimize_flow_graph','int __cdecl optimize_flow_graph(void)','int goes_to_kept(flow_block *from);\nint old_kept_break(flow_block *from);\nint __cdecl optimize_flow_graph(void)'),
    # 4096: with two labels in front of that jump (two ifs that end together), only the jumps to the nearer one are sent on
    ('shcpep','rewrite_branch_target_chains','/* 1024: a jump alone behind its label,','''short old_kept[64]; int old_kept_count;
static void old_keep_labels(code_node *b) {
  symbol *y;
  while (b && (y = find_label_symbol_of_label_only_block(b)) != 0) {
    if (!PEP_SWEND_KEPT(y->number)) old_kept[old_kept_count++ & 63] = y->number;
    b = find_preceding_nonempty_block(b);
  }
}
/* 1024: a jump alone behind its label,'''),
    ('shcpep','rewrite_branch_target_chains','LAB_00413018:\n','LAB_00413018:\n          if (old_setting("PEP_OLD_JUMP") & 4096) { old_keep_labels(pred_block); break; }\n'),
    ('shcpep','invert_cond_branch_over_jump','  if (((byte)g_stage_flags & 2) != 0) {\n    _printf(s_d_condbr_start','  if (old_setting("PEP_OLD_JUMP") & 4) return 0;\n  if (((byte)g_stage_flags & 2) != 0) {\n    _printf(s_d_condbr_start'),
    ('shcpep','delete_branch_to_next_label','  release_mode = 2;\n  rec = ','  if (old_setting("PEP_OLD_JUMP") & 8) return 0;\n  release_mode = 2;\n  rec = '),
    ('shcpep','move_target_block_after_jump',"  if ((op == OP_JUMP) || (op == OP_RETURN)) {\n    ok = rec","  if (old_setting(\"PEP_OLD_JUMP\") & 16) return 0;\n  if ((op == OP_JUMP) || (op == OP_RETURN)) {\n    ok = rec"),
    # SHC_ALIGN_FILE: 32 + n: the routine starts at an address that is n modulo 4
    ('shcasm','run_layout_passes',"b <= 0 || b > 30 ||","b <= 0 || b > 34 ||"),
    ('shcasm','run_layout_passes',"int __cdecl run_layout_passes","int gap_before(symbol *y,int shrink) { int n=ALIGN_PAD(y); return n < 32 ? 0 : (n - (y->value - shrink)) & 3; }\nint __cdecl run_layout_passes"),
    ('shcasm','run_layout_passes',"g_layout_shrink_pass0 - ALIGN_PAD(g_layout_symbol_pass0)","g_layout_shrink_pass0 - (ALIGN_PAD(g_layout_symbol_pass0) & 31 & -(ALIGN_PAD(g_layout_symbol_pass0) < 32))"),
    ('shcasm','resolve_next_pending_layout_record',"int __cdecl resolve_next","int gap_before(symbol *y,int shrink);\nint __cdecl resolve_next"),
    ('shcasm','resolve_next_pending_layout_record',"             (g_layout_symbol_pass1 <= g_layout_symbol_pass0))) {\n","             (g_layout_symbol_pass1 <= g_layout_symbol_pass0))) {\n        g_layout_shrink_pass1 = g_layout_shrink_pass1 - gap_before(g_layout_symbol_pass1,g_layout_shrink_pass1);\n"),
    ('shcasm','resolve_next_pending_layout_record',"      else {\n        g_layout_symbol_pass1->value =","      else {\n        g_layout_shrink_pass1 = g_layout_shrink_pass1 - gap_before(g_layout_symbol_pass1,g_layout_shrink_pass1);\n        g_layout_symbol_pass1->value ="),
    ('shcpep','delete_branch_to_next_label',"      if (*(short *)&label_rec->ea1 == dest_labno) {","      if (*(short *)&label_rec->ea1 == dest_labno && !(op == OP_JUMP && old_setting(\"PEP_OLD_JUMP\") & 32) && !(op == OP_RETURN && old_setting(\"PEP_OLD_JUMP\") & 64)) {"),
    # MDL_OLD_ENTRY: a constant kept in a register is loaded at the routine's entry, unless one block outside loops has all its uses
    # 2: also where they are in a loop. 4: or unless each use is reached from their common block with no other way into it. 16 and more: a try
    ('shcmdl','choose_const_dominator',"  dom = (bblock *)use[1];\n","  if (old_setting(\"MDL_OLD_ENTRY\") & 1) return;\n  dom = (bblock *)use[1];\n"),
    ('shcmdl','choose_const_dominator',"    if (lp != (loop *)0x0) {\n","    if (lp != (loop *)0x0) {\n      if (old_setting(\"MDL_OLD_ENTRY\") & 2) return;\n"),
    ('shcmdl','choose_const_dominator',"    *(undefined2 *)((int)reg->chain + 2) = 1;\n","    if (old_setting(\"MDL_OLD_ENTRY\") & 4) {\n      for (use = *(int **)((int)reg->chain + 8); use != (int *)0x0; use = (int *)*use) {\n        bblock *b = (bblock *)use[1];\n        for (; b != dom; b = b->prelst->block) if (b->prelst == 0 || b->prelst->next != 0) return;\n      }\n    }\n    if (old_setting(\"MDL_OLD_ENTRY\") >> 4 && dom->number > old_setting(\"MDL_OLD_ENTRY\") >> 4) return;\n    *(undefined2 *)((int)reg->chain + 2) = 1;\n"),
    # MDL_OLD_START: it is loaded before the first statement that uses it; if that is in an inlined routine, before the whole of that.
    # 1: where one block has all the uses; 2: also where a common one of theirs does; 4: at the routine's entry, if there is a choice on the way to the one block
    ('shcmdl','choose_const_dominator',"// entry: ","""/* the first statement of the inlined routine that a use is in, as far as it stands in the same block */
static il_node *old_start(bblock *b, il_node *use) {
  il_node *n, *top = (il_node *)0x0; node_list *l;
  for (n = use; n && n->parent; n = n->parent)
    if (n->op == IL_BLOCK && n->parent->op == IL_BLOCK) { if (*(unsigned char *)&n->val & 1) top = n; } else if (n->op == IL_BLOCK && n->parent->op != IL_E_BLOCK) break;
  if (top) for (l = b->ilnode; l; l = l->next) for (n = l->node; n; n = n->parent) if (n == top) return l->node;
  return use;
}
/* is the block the start of the routine, with no choice on the way to it? */
static int always_first(bblock *b) {
  while (b->prelst) { if (b->prelst->next) return 0; b = b->prelst->block; if (b->suclst && b->suclst->next) return 0; }
  return 1;
}
// entry: """),
    ('shcmdl','choose_const_dominator',"    *(undefined4 *)((int)reg->chain + 0x18) = *(undefined4 *)(*(int *)((int)reg->chain + 8) + 8);\n","    *(undefined4 *)((int)reg->chain + 0x18) = *(undefined4 *)(*(int *)((int)reg->chain + 8) + 8);\n    if (old_setting(\"MDL_OLD_START\") & 1 && *(short *)reg->chain != 4 && *(short *)reg->chain != 1) *(il_node **)((int)reg->chain + 0x18) = old_start((bblock *)last_use[1], *(il_node **)((int)reg->chain + 0x18));\n    if (old_setting(\"MDL_OLD_START\") & 4 && !always_first((bblock *)last_use[1]) && *(short *)reg->chain != 4 && *(short *)reg->chain != 1 && old_start((bblock *)last_use[1], (il_node *)((int *)*(int *)((int)reg->chain + 8))[2]) != (il_node *)((int *)*(int *)((int)reg->chain + 8))[2]) *(undefined2 *)((int)reg->chain + 2) = 0;\n"),
    ('shcmdl','choose_const_dominator',"        *(int *)((int)cdata + 0x18) = use[2];\n","        *(int *)((int)cdata + 0x18) = use[2];\n        if (old_setting(\"MDL_OLD_START\") & 2 && *(short *)reg->chain != 4 && *(short *)reg->chain != 1) *(il_node **)((int)cdata + 0x18) = old_start(dom, (il_node *)use[2]);\n"),
    # PEP_OLD_EXT, what isn't done: 1: a second extension dropped; 2: an extension before a narrow store dropped; 4: post-increments put off
    ('shcpep','delete_redundant_extensions','\n  \n  blocked = false;\n','\n  \n  if (old_setting("PEP_OLD_EXT") & 1) return 0;\n  blocked = false;\n'),
    # PEP_OLD_COPY 8: a constant stored as a char or a short and loaded again is copied, as a long is. 16: but not a short that is loaded to r0
    ('shcpep','delete_store_load_pairs','// entry: 0040c370\n',"""static int stores_constant(code_node *node, psd *store) {
  psd *p, *from = 0; uchar reg = store->ea1->base;
  if (!(old_setting("PEP_OLD_COPY") & 8) || (store->flg & 3) == 3) return 0;
  for (p = node->psd; p && p != store; p = find_next_psd_record(node,p)) if (record_changes_register(p,reg) == 1) from = p;
  return p && from && from->op == OP_MOVI && from->ea1 && (from->ea1->type & 0x1f) == 7;
}
// entry: 0040c370
"""),
    ('shcpep','delete_store_load_pairs','(((store_rec->flg & 3U) == 2 && ','((((store_rec->flg & 3U) == 2 || store_rec->ea1 && (store_rec->ea1->type & 0x1f) == 1 && stores_constant(node,store_rec)) && '),
    ('shcpep','delete_store_load_pairs','            else {\n              uVar1 = record_changes_register(later_rec,reg);\n','            else {\n              if (old_setting("PEP_OLD_COPY") & 8 && (store_rec->flg & 3U) != 2 && op == OP_ADD && later_rec->ea1 && (later_rec->ea1->type & 0x1f) == 7 && later_rec->ea1->disp == 0 && !later_rec->ea1->labels) { delete_psd_record(later_rec); goto LAB_0040c6d6; }\n              uVar1 = record_changes_register(later_rec,reg);\n'),
    ('shcpep','delete_store_load_pairs','              new_ea = copy_ea(store_rec->ea1);\n','              later_rec->flg = later_rec->flg & ~3 | 2;\n              new_ea = copy_ea(store_rec->ea1);\n'),
    ('shcpep','delete_store_load_pairs','((bVar3 & 3) != 2)) goto','((bVar3 & 3) != (store_rec->flg & 3U)) || (old_setting("PEP_OLD_COPY") & 16 && (bVar3 & 3) == 1 && uVar1 == 0 && reg != 0)) goto'),
    ('shcpep','delete_extensions_before_narrow_stores','\n  \n  call_mode = 0;\n','\n  \n  if (old_setting("PEP_OLD_EXT") & 2) return 0;\n  call_mode = 0;\n'),
    ('shcpep','defer_post_increments','\n  \n  do {\n','\n  \n  if (old_setting("PEP_OLD_EXT") & 4) return 0;\n  do {\n'),
    # MDL_OLD_CAST, what isn't done: 1: operations made narrower; 2: the same for x op= y; 4: bit tests on chars; 8: conversions simplified
    ('shcmdl','narrow_expression_size',"  op = node->op;\n  if (((((((char)op < ' ') || ((op & IL_NON_F0) == IL_CALL)) || ('g' < (char)op)) ||\n",'  if (old_setting("MDL_OLD_CAST") & 1) return node;\n  op = node->op;\n  if (((((((char)op < \' \') || ((op & IL_NON_F0) == IL_CALL)) || (\'g\' < (char)op)) ||\n'),
    ('shcmdl','narrow_compound_assignment','  node_type = node->type;\n','  if (old_setting("MDL_OLD_CAST") & 2) return node;\n  node_type = node->type;\n'),
    ('shcmdl','narrow_bit_test_to_char','  parent = left->parent;\n','  if (old_setting("MDL_OLD_CAST") & 4) return left->parent;\n  parent = left->parent;\n'),
    ('shcmdl','simplify_cast','  parent = node->parent;\n','  if (old_setting("MDL_OLD_CAST") & 8) return node;\n  parent = node->parent;\n'),
    # 16: x op= y with a converted y; 32: comparisons; 64: the other operations; 128 a conversion to the type it has; 256 int and long; 512 one conversion after another
    ('shcmdl','narrow_expression_size',"    kind = classify_size_conversion(node->type,operand->type,operand->child->type);\n","    if (old_setting(\"MDL_OLD_CAST\") & 16) return node;\n    kind = classify_size_conversion(node->type,operand->type,operand->child->type);\n"),
    ('shcmdl','narrow_expression_size',"  else if ((op & IL_NON_F8) == IL_EQ) {\n","  else if ((op & IL_NON_F8) == IL_EQ) {\n    if (old_setting(\"MDL_OLD_CAST\") & 32) return node;\n"),
    ('shcmdl','narrow_expression_size',"    kind = classify_size_conversion(bVar4,op_type,wide_type);\n","    if (old_setting(\"MDL_OLD_CAST\") & 64) return node;\n    kind = classify_size_conversion(bVar4,op_type,wide_type);\n"),
    ('shcmdl','simplify_cast',"  if (new_type == inner_type) {\n","  if (new_type == inner_type && !(old_setting(\"MDL_OLD_CAST\") & 128)) {\n"),
    ('shcmdl','simplify_cast',"    if (iVar1 == inner_unsigned) {\n","    if (iVar1 == inner_unsigned && !(old_setting(\"MDL_OLD_CAST\") & 256)) {\n"),
    ('shcmdl','simplify_cast',"  if ((iVar1 == 0) && (parent->op == IL_CAST)) {\n","  if ((iVar1 == 0) && (parent->op == IL_CAST) && !(old_setting(\"MDL_OLD_CAST\") & 512)) {\n"),
    # MDL_OLD_MASK: the front end makes the constant of `x &= ~0x26` x's type, H'FFD9; back to the int it was, so that mov #-39 does.
    # 1: x of 16 bits; 2: of 8 bits. (A constant that fits as it is written, 0xffd9, comes here as an int.)
    ('shcmdl','opt_exp',"  flag = node->flag;\n","""  if ((node->op & IL_NON_F0) == IL_A_ADD && node->op != IL_ASSIGN && node->child && node->child->next && node->child->next->op == IL_CONST) {
    il_node *c = node->child->next;
    if (c->type == 0xc && (old_setting("MDL_OLD_MASK") & 1) && (c->val & 0x8000)) { c->type = 0x10; c->val |= 0xffff0000; }
    if (c->type == 4 && (old_setting("MDL_OLD_MASK") & 2) && (c->val & 0x80)) { c->type = 0x10; c->val |= 0xffffff00; }
  }
  flag = node->flag;
"""),
    # 4: `x & 0xffff` stays an and, with H'0000FFFF from the pool; 8: `x &= 0xffff` too. (5.0 makes a conversion, extu.w.)
    ('shcmdl','simplify_bitand_bitor',"      uVar5 = is_const_value(piVar4,0xffff,node->type);\n","      uVar5 = is_const_value(piVar4,0xffff,node->type);\n      if (uVar5 != 0 && (old_setting(\"MDL_OLD_MASK\") & 4)) return node;\n"),
    ('shcmdl','simplify_and_or_assign',"      uVar2 = is_const_value(piVar1,0xffff,node->type);\n","      uVar2 = is_const_value(piVar1,0xffff,node->type);\n      if (uVar2 != 0 && (old_setting(\"MDL_OLD_MASK\") & 8)) return node;\n"),
    # GEN_OLD_R0: a byte or word at @(d,rN) is loaded to r0 only. Where 5.0 then keeps it there, the older one copies it: 1: the right side
    # of an assignment; 2, 4: right and left side of an operator; 8: a tested value; 16: a conversion
    ('shcgen','generate_assign_node','          }\n        }\n        node->desc->pref_regs = 1;\n','          }\n        }\n        if (!(old_setting("GEN_OLD_R0") & 1)) node->desc->pref_regs = 1;\n'),
    ('shcgen','generate_operator_by_template','    iVar5 = operand_access_needs_r0(opnd_ea,right->type);\n','    iVar5 = old_setting("GEN_OLD_R0") & 2 ? 0 : operand_access_needs_r0(opnd_ea,right->type);\n'),
    ('shcgen','generate_operator_by_template','  bVar8 = iVar5 != 0;\n','  bVar8 = iVar5 != 0 && !(old_setting("GEN_OLD_R0") & 4);\n'),
    ('shcgen','assign_condition_value_registers','      result = operand_access_needs_r0(value_ea,node->type);\n','      result = old_setting("GEN_OLD_R0") & 8 ? 0 : operand_access_needs_r0(value_ea,node->type);\n'),
    # GEN_OLD_DIV 8: `(short)(1000 / s)` with a short s is a division of shorts (_divws); `(short)(s / 3)` isn't
    ('shcgen','prepare_cast_node','  child_node = node->child;\n',"""  child_node = node->child;
  if (old_setting("GEN_OLD_DIV") & 8 && (node->type & 0xfc) == 8 && child_node->op == IL_DIV && (other_operand = child_node->child)->op == IL_CONST && other_operand->val == (short)other_operand->val &&
      other_operand->next->op == IL_CAST && (other_operand->next->child->type & 0xfc) == 8) {
    gen_node *by = other_operand->next->child;
    by->next = other_operand->next->next; by->parent = child_node; other_operand->next = by;
    other_operand->type = child_node->type = 8;
  }
"""),
    ('shcgen','prepare_cast_node','(iVar2 = operand_access_needs_r0(operand,child_node->type), iVar2 != 0)','(iVar2 = old_setting("GEN_OLD_R0") & 16 ? 0 : operand_access_needs_r0(operand,child_node->type), iVar2 != 0)'),
    # MDL_OLD_IMM, `(x & 4) == 4`: 4 is used twice, so it goes to a register. 5.0 takes the 4 of any == for an immediate that costs nothing.
    # 1: with the same constant; 2: with any
    ('shcmdl','is_immediate_operand','// entry: ','static il_node *old_const(il_node *n) {\n  while (n && n->op == IL_CAST) n = n->child;\n  if (n && n->op == IL_ID) n = find_constant_value(n);\n  return n && n->op == IL_CONST ? n : (il_node *)0x0;\n}\n/* is the mask that constant? Asked again when both are names for registers: then what was seen the first time counts */\nstatic int old_same(il_node *op, il_node *mask, uint value) {\n  il_node *c = old_const(mask->child->next);\n  if (!c) c = old_const(mask->child);\n  if (c) op->unknown_0e[0] = c->val == (int)value ? 1 : 2;\n  return op->unknown_0e[0] != 2;\n}\n// entry: '),
    ('shcmdl','is_immediate_operand','  case IL_EQ:\n  case IL_NE:\n    if ((-0x81 < (int)value) && ((int)value < 0x80)) {\n','  case IL_EQ:\n  case IL_NE:\n    if ((op->op & IL_NON_F8) == IL_EQ && operand_no == 2) {\n      int old = old_setting("MDL_OLD_IMM"); il_node *l = op->child;\n      while (l->op == IL_CAST) l = l->child;\n      if (l->op == IL_B_AND && (old & 2 || old & 1 && old_same(op, l, value))) return 0;\n    }\n    if ((-0x81 < (int)value) && ((int)value < 0x80)) {\n'),
    # PEP_OLD_SLOT, what isn't put behind a bt or bf from where the two ways meet: 1: anything; 2: with an else
    ('shcpep','fill_cond_branch_slot_from_target','  if (((byte)g_stage_flags & 2) != 0) {\n    _printf(s_delaymov_start','  { int old = old_setting("PEP_OLD_SLOT"); if ((old & 3) == 1) return 0; }\n  if (((byte)g_stage_flags & 2) != 0) {\n    _printf(s_delaymov_start'),
    ('shcpep','fill_cond_branch_slot_from_target','  if ((((fall_block != (code_node *)0x0) && (fall_block->labno == 0)) &&','  if ((old_setting("PEP_OLD_SLOT") & 3) == 2 && fall_block != (code_node *)0x0 && fall_block->target_labno != 0) return 0;\n  if ((((fall_block != (code_node *)0x0) && (fall_block->labno == 0)) &&'),
    # PEP_OLD_CONST: in x &= c and x |= c the constant is loaded before the r0 of the variable's @(r0,rN): 1: &=; 2: |=
    ('shcpep','fill_branch_delay_slots','// entry: 00415860\n','static int old_imm(psd *r) {     /* the register a record loads a constant into, or -1 */\n  if (r == (psd *)0x0 || r->op != OP_MOV && r->op != OP_MOVI || r->ea1 == (ea *)0x0 || r->ea2 == (ea *)0x0 || (r->ea1->type & 0x1f) != 7 || (r->ea2->type & 0x1f) != 1) return -1;\n  return r->ea2->base;\n}\nstatic void old_const_first(code_node *n) {\n  int bits = old_setting("PEP_OLD_CONST"); psd *a, *b, *c, *d, t; ea *e;\n  if (bits == 0) return;\n  for (; n != (code_node *)0x0; n = n->next_block) {\n    for (a = n->psd; a != (psd *)0x0; a = find_next_psd_record(n,a)) {\n      if (old_imm(a) != 0 || (b = find_next_psd_record(n,a)) == (psd *)0x0 || old_imm(b) < 1 || (c = find_next_psd_record(n,b)) == (psd *)0x0) continue;\n      if (c->op != OP_MOV || c->ea1 == (ea *)0x0 || c->ea2 == (ea *)0x0 || (c->ea1->type & 0x1f) != 9 || (c->ea2->type & 0x1f) != 1) continue;\n      if ((d = find_next_psd_record(n,c)) == (psd *)0x0 || d->op != OP_AND && d->op != OP_OR || d->ea1 == (ea *)0x0 || d->ea2 == (ea *)0x0) continue;\n      if (!(d->op == OP_AND && bits & 1 || d->op == OP_OR && bits & 2) || (e = d->ea1, (e->type & 0x1f) != 1) || e->base != old_imm(b) || (d->ea2->type & 0x1f) != 1 || d->ea2->base != c->ea2->base) continue;\n      t = *a; *a = *b; *b = t;\n    }\n  }\n}\n// entry: 00415860\n'),
    ('shcpep','fill_branch_delay_slots',"  filled = '\\0';\n  do {\n","  filled = '\\0';\n  old_const_first(list);\n  do {\n"),
    # MDL_DEBUG: Hitachi's own flags for printing its trees, for a look inside
    ('shcmdl','initialize_optimizer','  g_debug_flags = *(uint *)(g_options->unknown_125 + 7);\n','  g_debug_flags = *(uint *)(g_options->unknown_125 + 7);\n  if (old_setting("MDL_DEBUG")) g_debug_flags = old_setting("MDL_DEBUG");\n'),
    # GEN_OLD_EXT, what is extended all the same: 1: chars and shorts compared with each other; 2: those only tested; 4: an int cast
    # to a char or short; 8: such a cast of what is in memory
    ('shcgen','generate_operator_by_template',"  if (((('_' < (char)node->op) && ((char)node->op < 'h')) && (left_opnd->op == IL_CAST)) &&\n",'  if (!(old_setting("GEN_OLD_EXT") & 1) && (((\'_\' < (char)node->op) && ((char)node->op < \'h\')) && (left_opnd->op == IL_CAST)) &&\n'),
    ('shcgen','prepare_cast_node',"      if (node->desc->usage != '\\x01') {\n        return;\n",'      if (node->desc->usage != \'\\x01\' || (old_setting("GEN_OLD_EXT") & 2)) {\n        return;\n'),
    ('shcgen','prepare_cast_node',"  if (((usage != '\\0') && ((node->type & 0xe0) != 0x20)) &&\n",'  if (((usage != \'\\0\') && ((node->type & 0xe0) != 0x20)) && !(old_setting("GEN_OLD_EXT") & 4) &&\n'),
    ('shcgen','prepare_cast_node','      flags_p = &node->desc->flags7;\n      *flags_p = *flags_p | 2;\n    }\n','      flags_p = &node->desc->flags7;\n      if (!(old_setting("GEN_OLD_EXT") & 8)) *flags_p = *flags_p | 2;\n    }\n'),
    # 8: before the value of *p++ gets a register, one is taken that a copy of p was in; 16: for *--p too; that one is as good as any for the next
    # value: 512: if this one is put into a variable and tested; 1024: if it is only tested. 4096: if it is multiplied, one
    # is taken even if it is in use
    ('shcgen','prepare_dereference_node',"    else {\n      fill_ea(&node->desc->value,'\\x04',cVar6,-1,'\\0',0,(label_ref *)0x0);\n    }\n",'    else {\n      fill_ea(&node->desc->value,\'\\x04\',cVar6,-1,\'\\0\',0,(label_ref *)0x0);\n    }\n    if (old_setting("GEN_OLD_PICK") & 8 && child->op == IL_POI || old_setting("GEN_OLD_PICK") & 16 && child->op == IL_PRD) {\n      gen_node *up = node->parent;\n      while (up != 0 && up->op == IL_CAST) up = up->parent;\n      if (old_setting("GEN_OLD_PICK") & 4096 && up != 0 && up->op == IL_MUL) choose_general_register(1 << cVar6,0,\'\\0\');\n      else choose_general_register(node->desc->busy_regs | child->desc->busy_regs | 1 << cVar6,0,\'\\0\');\n      if (old_setting("GEN_OLD_PICK") & 512 && (up == 0 || up->op == IL_ASSIGN && up->child != 0 && up->child->op == IL_ID && up->desc->usage)) g_last_chosen_reg = -1;\n      if (old_setting("GEN_OLD_PICK") & 1024 && up != 0 && up->op != IL_ASSIGN && !(old_setting("GEN_OLD_PICK") & 4096 && up->op == IL_MUL) && !(up->child != 0 && up->child->next != 0 && up->child->next->op != IL_CONST)) g_last_chosen_reg = -1;\n    }\n'),
    # GEN_OLD_R0 128: what is copied from one place in memory to another isn't loaded into the register that points to it
    ('shcgen','generate_assign_node','  uVar4 = result_reg_exclusion_mask(node);\n','''  uVar4 = result_reg_exclusion_mask(node);
  if (old_setting("GEN_OLD_R0") & 128 && right->op != IL_ASSIGN && !(node->parent && node->parent->op == IL_ASSIGN) && !((right->type & 0xe0) == 0 && (right->type & 0xf8) <= 8) && (((right->desc->value).type & 0x1f) == 2 || ((right->desc->value).type & 0x1f) == 8) && ((left->desc->value).type & 0x1f) != 1) uVar4 |= ea_register_mask(&right->desc->value);
'''),
    # 32: a value isn't made in r0 because it will be stored to @(d,rN); 64: nor kept out of it because it was loaded from there
    ('shcgen','generate_assign_node','  if (needs_r0 != 0) {\n    right->desc->pref_regs = 1;\n','  if (needs_r0 != 0 && !(old_setting("GEN_OLD_R0") & 32)) {\n    right->desc->pref_regs = 1;\n'),
    ('shcgen','generate_operator_by_template','        iVar5 = operand_access_needs_r0(opnd_ea,left_opnd->type);\n        if (iVar5 != 0) {\n','        iVar5 = operand_access_needs_r0(opnd_ea,left_opnd->type);\n        if (iVar5 != 0 && !(old_setting("GEN_OLD_R0") & 64)) {\n'),
    # 2048: x |= n, x &= n, x ^= n start the choice of registers afresh, if x is reached by a pointer that is in memory itself: *t->p |= n
    # 65536: and if x is an element of a table, t->m[i] |= n; 131072: and if it is a short too far into a struct for an offset, n from 0 to 255
    ('shcgen','generate_statement_expression',"  initialize_node_descriptor_and_operand_slots(stmt);\n","""  initialize_node_descriptor_and_operand_slots(stmt);
  if (old_setting("GEN_OLD_PICK") & 8192 && (stmt->op == IL_A_AND || stmt->op == IL_A_XOR || stmt->op == IL_A_OR) && stmt->child->op == IL_QUALIFY && stmt->child->child->op == IL_ASTER && stmt->child->child->child->op == IL_ID && stmt->child->child->child->lreg == 0) g_last_chosen_reg = -1;
  if (old_setting("GEN_OLD_PICK") & 2048 && (stmt->op == IL_A_AND || stmt->op == IL_A_XOR || stmt->op == IL_A_OR) && stmt->child->op == IL_ASTER && (stmt->child->child->op == IL_QUALIFY || stmt->child->child->op == IL_ASTER)) g_last_chosen_reg = -1;
  if (old_setting("GEN_OLD_PICK") & 65536 && (stmt->op == IL_A_AND || stmt->op == IL_A_XOR || stmt->op == IL_A_OR) && stmt->child->op == IL_ASTER && (stmt->child->child->op == IL_ADD || stmt->child->child->op == IL_PLUS) && stmt->child->child->child && stmt->child->child->child->next && stmt->child->child->child->next->op != IL_CONST) g_last_chosen_reg = -1;
  if (old_setting("GEN_OLD_PICK") & 131072 && (stmt->op == IL_A_AND || stmt->op == IL_A_XOR || stmt->op == IL_A_OR) && (stmt->child->type & 0xf8) == 8 && stmt->child->next && stmt->child->next->op == IL_CONST && (unsigned long)stmt->child->next->val < 256 && (stmt->child->op == IL_QUALIFY && stmt->child->val2 > 30 || stmt->child->op == IL_ASTER && (stmt->child->child->op == IL_ADD || stmt->child->child->op == IL_PLUS) && stmt->child->child->child && stmt->child->child->child->next && stmt->child->child->child->next->op == IL_CONST && (stmt->child->child->child->op == IL_QUALIFY ? stmt->child->child->child->val2 : 0) + (int)stmt->child->child->child->next->val > 30)) g_last_chosen_reg = -1;
"""),
    # GEN_OLD_LAST 256: `x->n++;`, `x->n -= 6;` with a char or short reached by r0: r0 counts as the register chosen last
    ('shcgen','generate_statement_expression','  emit_node_code(stmt);\n','  if (old_setting("GEN_OLD_LAST") & 256 && (stmt->type & 0xe0) == 0 && (stmt->type & 0xf8) <= 8 && stmt->op != IL_ASSIGN && stmt->child && (stmt->child->desc->value.type & 0x1f) == 9) g_last_chosen_reg = 0;\n  emit_node_code(stmt);\n'),
    # GEN_OLD_BITS: a bit field is written by calling the library (_bfslu): 1: one in 32 bits; 2: any
    ('shcgen','select_bit_field_assign_template','LAB_00430d66:\n  if (!found) {\n','LAB_00430d66:\n  if (old_setting("GEN_OLD_BITS") & 2 || old_setting("GEN_OLD_BITS") & 1 && ((node->type & 0xf8) == 0x10 || (node->type & 0xf8) == 0x18)) found = false;\n  if (old_setting("GEN_OLD_BITS") & 4 && child->next && (child->next->op == IL_CONST || child->next->desc->opnd_class == 2) && node->desc->bit_offset % 8 + node->desc->bit_width < 9) { found = true; chosen = (tmpl_header *)&g_tmpl_aassgn016; }\n  if (!found) {\n'),
    # PEP_OLD_EXT, done once more when all of a block is there (5.0 does it before the block's last 15 records are joined to it):
    # 8: extensions before chars and shorts are stored; 16: extensions of what is extended already
    ('shcpep','load_next_code_node_list','  labno = head->labno;\n','  if (old_setting("PEP_OLD_EXT") & 16) delete_redundant_extensions(head);\n  if (old_setting("PEP_OLD_EXT") & 8) delete_extensions_before_narrow_stores(head);\n  labno = head->labno;\n'),
    # 32: a constant loaded into the register ends the use of what was in it, whatever its size (to 5.0 one of another size is a use); 64: r0
    # only; 128: extensions within a register other than r0 stay; 256: and those from one register to another; 1024: any other than the one extended, if the
    # constant is below 0 or an address; 2048: a local variable loaded into the register ends it too (to 5.0 that is a use)
    # 16384: 1024 only where a char was stored and the constant is below -128 or an address
    # 4096: but not a constant that r0 gets from the pool; 8192: nor an address or a constant of 32 bits that another register gets
    ('shcpep','delete_extensions_before_narrow_stores','  if (overwrite != (psd *)0x0) {\n    if (!blocked) goto LAB_00404405;\n','  if (overwrite != (psd *)0x0) {\n    if (overwrite->op == OP_MOVI && !(old_setting("PEP_OLD_EXT") & (used_reg == 0 ? 4096 : 8192) && ((overwrite->ea1->type & 0x1f) != 7 || (int)overwrite->ea1->disp < (used_reg == 0 ? -128 : -32768) || (int)overwrite->ea1->disp > 127)) && (old_setting("PEP_OLD_EXT") & 32 || old_setting("PEP_OLD_EXT") & 64 && used_reg == 0 || old_setting("PEP_OLD_EXT") & 1024 && used_reg != clobbered_reg && !((overwrite->ea1->type & 0x1f) == 7 && (int)overwrite->ea1->disp >= 0) && !(old_setting("PEP_OLD_EXT") & 16384 && (size != 0 || (overwrite->ea1->type & 0x1f) == 7 && (int)overwrite->ea1->disp >= -128)))) blocked = false;\n    if (overwrite->op == OP_MOV_LOC && old_setting("PEP_OLD_EXT") & 2048) blocked = false;\n    if (!blocked) goto LAB_00404405;\n'),
    ('shcpep','delete_extensions_before_narrow_stores','      rec = find_next_psd_record(node,ext);\n','      rec = find_next_psd_record(node,ext);\n      if (used_reg != 0 && old_setting("PEP_OLD_EXT") & (used_reg == clobbered_reg ? 128 : 256)) rec = (psd *)0x0;\n'),
    # 64: the constant of `++n > 5` is loaded for the test alone; 256, 512: but if n isn't a variable by itself, it counts as a use when the
    # registers are given out, in the weights (256) and the candidates (512); 4096, 8192: the same for a plain n, no difference seen
    # 4: a constant put into a bit field is a use like any other: |: 8, &: 16: so are those of chars and shorts
    # MDL_OLD_SIGN: the 0 of a comparison is read from the register that the block's other 0s are in (1), and that of `> 0` and `<= 0` counts
    # as one of them (2; 4: those of `< 0` and `>= 0` too). 8, 16: it can be the first of them
    ('shcmdl','is_immediate_operand',"  case IL_LT:\n  case IL_LE:\n  case IL_GT:\n  case IL_GE:\n","  case IL_LT:\n  case IL_LE:\n  case IL_GT:\n  case IL_GE:\n    if (value == 0 && (op->type & 4) == 0 && old_setting(\"MDL_OLD_SIGN\") & (old_group == 0 ? 1 : op->op == IL_GT || op->op == IL_LE ? old_group == 1 ? 2 : 8 : old_group == 1 ? 4 : 16)) break;\n    if (old_setting(\"MDL_OLD_IMM\") & 32 && (op->type & 4) == 0 && (int)value > 0 && (int)value < 0x80) return 1;\n    if (old_setting(\"MDL_OLD_IMM\") & 64 && (op->type & 4) == 0 && (int)value > 0 && (int)value < 0x80 && (op->child->op == IL_A_ADD && !(old_setting(\"MDL_OLD_IMM\") & old_group << 12) || op->child->op == IL_PRI && !(old_setting(\"MDL_OLD_IMM\") & old_group << 8))) return 1;\n"),
    ('shcmdl','is_immediate_operand','// entry: ','int old_group, old_fits;\n// entry: '),
    ('shcmdl','collect_register_candidate','// entry: ','extern int old_group, old_fits;\n// entry: '),
    ('shcmdl','weigh_common_expression_candidates','// entry: ','extern int old_group, old_fits;\n// entry: '),
    ('shcmdl','collect_register_candidate','ARGCONST_FIT(4,operand->parent,iVar1,value,0)','(old_group = 2, old_fits = ARGCONST_FIT(4,operand->parent,iVar1,value,0), old_group = 0, old_fits)'),
    # MDL_OLD_FOUR=1: a long loop is written out four times only if its rounds can be divided by four; 5.0 adds a second loop for the rest
    # 2: nor then
    ('shcmdl','unroll_loop_by_four','  if ((lp->repet != 0) && (','  if (!(old_setting("MDL_OLD_FOUR") & 2) && (lp->repet != 0) && ('),
    ('shcmdl','unroll_loop_by_four','            if (op != IL_NE) {','            if (op != IL_NE && !old_setting("MDL_OLD_FOUR")) {'),
    # MDL_OLD_COUNT: the rounds of a loop aren't counted if its counter is 1: an unsigned short, 2: a short, 4: an unsigned char, 8: a char
    ('shcmdl','compute_loop_trip_counts','        find_loop_induction_in_block(block);\n','        int kind = (lhs_op == IL_CAST ? test->child->child : test->child)->type & 0xfc;\n        if (old_setting("MDL_OLD_COUNT") & (kind == 0xc ? 1 : kind == 8 ? 2 : kind == 4 ? 4 : kind == 0 ? 8 : 0)) return;\n        find_loop_induction_in_block(block);\n'),
    # MDL_OLD_DO=1: a `do ... while` of a known number of rounds is written out twice or three times too, not only a `for`; 5.0 can, but never gets there
    ('shcmdl','unroll_counted_loops','  if (lp->start->bn_next != lp->exit) goto LAB_00411c4f;','  if (lp->start->bn_next != lp->exit && !(old_setting("MDL_OLD_DO") && lp->start == lp->exit && lp->node->op == IL_DO)) goto LAB_00411c4f;'),
    ('shcmdl','find_loop_induction',"""  if ((((node->cmnexp != (il_node *)0x0) && (du = node->cmnexp->duptr, du != (dutbl *)0x0)) &&
      (1 < du->count)) && (du->count < 3)) {
    step_item = step_link;
    for (def = du->links;""","""  du = node->cmnexp ? node->cmnexp->duptr : 0;
  if (du && du->count == 1 && old_setting("MDL_OLD_DO") && node->parent->op != IL_CAST && g_cur_loop->node->op == IL_DO && (piVar1 = du->links->node) && piVar1->duptr &&
      (piVar1->op == IL_PRI || piVar1->op == IL_PRD || piVar1->op == IL_POI || piVar1->op == IL_POD || piVar1->op == IL_A_ADD || piVar1->op == IL_A_SUB) &&
      g_cur_loop->start->number <= piVar1->duptr->block->number && piVar1->duptr->block->number <= g_cur_loop->exit->number && piVar1->child->cmnexp)
    du = piVar1->child->cmnexp->duptr;
  if (du != (dutbl *)0x0 && (1 < du->count) && (du->count < 3)) {
    step_item = step_link;
    for (def = du->links;"""),
    ('shcmdl','unroll_loop_by_four','          if (lp->lstep == 0) {','          if (lp->lstep == 0 || old_setting("MDL_OLD_DO")) {'),
    # MDL_OLD_RUNS=1: a loop whose rounds were counted needs no test in front, also when its test has become one of a pointer to a table since
    ('shcmdl','compute_loop_trip_counts','        compute_loop_trip_count(test);\n','        compute_loop_trip_count(test);\n        if (old_setting("MDL_OLD_RUNS")) {\n          if (lp->repet != 0) lp->node->flag2 |= 0x4000;\n          else if (!(lp->node->flag2 & 0x4000) && lp->lstep == 0 && test->child->next->op != IL_CONST) lp->node->flag2 |= 0x8000;\n          else if (lp->node->flag2 & 0x4000 && test->child->next->op != IL_CONST) lp->flag |= 0x8000;\n        }\n'),
    # MDL_OLD_ZERO: a 0 used twice in one block isn't kept in a register, if the first is put away inside braces, such as a macro's, that end before
    # the second
    ('shcmdl','weigh_common_expression_candidates','// entry: ',"""/* the braces that a node stands in */
static il_node *old_braces(il_node *n) { while (n && n->op != IL_BLOCK) n = n->parent; return n; }
static int old_apart(const_data *cdata) {
  const_use *use; il_node *n, *at[2], *b; int k = 0;
  for (use = cdata->uses; use; use = use->next)
    for (n = use->node; n; n = n->cmnexp ? n->refchn : 0) {
      if (n->op != IL_CONST || n->val != 0 || !n->parent || n->parent->op != IL_ASSIGN || k == 2 || use->block != cdata->uses->block) return 0;
      at[k++] = n;
    }
  if (k != 2) return 0;
  b = old_braces(at[1]);
  for (n = old_braces(at[0]); n && n != b; n = old_braces(n->parent)) if (old_braces(n->parent) == b) return 1;
  return 0;
}
// entry: """),
    ('shcmdl','weigh_common_expression_candidates','      if (1 < priority) {\n','      if (old_setting("MDL_OLD_ZERO") && priority == 2 && old_apart(cdata)) priority = 0;\n      if (1 < priority) {\n'),
    ('shcmdl','weigh_common_expression_candidates','ARGCONST_FIT(1,node->parent,iVar1,value,use)','(old_group = 1, old_fits = ARGCONST_FIT(1,node->parent,iVar1,value,use), old_group = 0, old_fits)'),
    ('shcmdl','is_immediate_operand','    if (op->child->op == IL_B_QUALIFY) {\n','    if (op->child->op == IL_B_QUALIFY && !(old_setting("MDL_OLD_IMM") & 4)) {\n'),
    ('shcmdl','is_immediate_operand','  case IL_A_OR:\n    kind = op->type & 0xf8;\n','  case IL_A_OR:\n    if (old_setting("MDL_OLD_IMM") & 8) break;\n    kind = op->type & 0xf8;\n'),
    ('shcmdl','is_immediate_operand','  case IL_A_AND:\n    kind = op->type & 0xf8;\n','  case IL_A_AND:\n    if (old_setting("MDL_OLD_IMM") & 16) break;\n    kind = op->type & 0xf8;\n'),
    ('shcmdl','is_immediate_operand',"    if (old_setting(\"MDL_OLD_IMM\") & 16) break;\n","    if (old_setting(\"MDL_OLD_IMM\") & 16) break;\n    if (old_setting(\"MDL_OLD_IMM\") & 128 && op->op == IL_B_AND && value == 0x80 && op->child->op != IL_CAST) return 1;\n"),
    ('shcmdl','weigh_common_expression_candidates','->parent->child->op != IL_B_QUALIFY)','->parent->child->op != IL_B_QUALIFY || old_setting("MDL_OLD_IMM") & 4)'),
    ('shcmdl','materialize_constant_lreg','->parent->child->op != IL_B_QUALIFY)','->parent->child->op != IL_B_QUALIFY || old_setting("MDL_OLD_IMM") & 4)'),
    ('shcmdl','write_lreg_numbers','->parent->child->op != IL_B_QUALIFY)','->parent->child->op != IL_B_QUALIFY || old_setting("MDL_OLD_IMM") & 4)'),
    # MDL_OLD_COPY: `b = a`, both in registers: 5.0 gives them one register if it can. 1: never
    ('shcmdl','coalesce_copy_webs','  plVar3 = g_lreg_list;\n  do {\n','  old_pair_count = 0;\n  if (old_setting("MDL_OLD_COPY") & 1) return 0;\n  plVar3 = g_lreg_list;\n  do {\n'),
    # MDL_OLD_COPY: `b = a`, both in registers: 5.0 gives them one register if it can. 1: never; 2: not if a is a variable that got what a pointer gave (a = *p)
    ('shcmdl','coalesce_copy_webs','  plVar3 = g_lreg_list;\n  do {\n','  old_pair_count = 0;\n  if (old_setting("MDL_OLD_COPY") & 1) return 0;\n  plVar3 = g_lreg_list;\n  do {\n'),
    ('shcmdl','coalesce_copy_webs','// entry: ','''void *old_pairs[2][64]; int old_pair_count;
static int old_apart(lreg *b, dutbl *def) {     /* b = a, and a what a pointer gave: they stay apart */
  if (!(old_setting("MDL_OLD_COPY") & 2) || def->node->child->next->op != IL_ASTER || def->node->child->symx <= 0) return 0;
  if (old_pair_count < 64) { old_pairs[0][old_pair_count] = b; old_pairs[1][old_pair_count++] = (void *)def->node->val3; }
  return 1;
}
// entry: '''),
    ('shcmdl','coalesce_copy_webs','if ((((def != (dutbl *)0x0) && (def->node->op == IL_ASSIGN)) &&','if ((((def != (dutbl *)0x0) && (def->node->op == IL_ASSIGN) && !old_apart(plVar3, def)) &&'),
    # 4: and not in the same place on the stack either
    ('shcmdl','allocate_registers','// entry: ','extern void *old_pairs[2][64]; extern int old_pair_count;\n// entry: '),
    ('shcmdl','allocate_registers','    sort_lregs_by_profit();\n','''    sort_lregs_by_profit();
    if (old_setting("MDL_OLD_COPY") & 4) {
      int i; void *x[2], *y[2];
      for (i = 0; i < old_pair_count; i++) { x[0] = y[0] = 0; x[1] = old_pairs[0][i]; y[1] = old_pairs[1][i]; add_lreg_clash(x, y); }
    }
'''),
    # PEP_OLD_COPY: what *p++ gives and is stored by the next instruction, and not used after that, goes through r1
    ('shcpep','form_predecrement_postincrement_addressing','// entry: 004120d0\n','''static void old_copy(code_node *node, psd *load, psd *add) {
  psd *store = find_next_psd_record(node, load), *r; uint x, seen = 0;
  if (store == add && store) store = find_next_psd_record(node, store);
  x = load->ea2->base;
  if (!store || x > 3 || x == 1 || store->op != OP_MOV || (store->ea1->type & 0x1f) != 1 || store->ea1->base != x) return;
  if ((store->ea2->type & 0x1f) != 2 && ((store->ea2->type & 0x1f) != 8 || store->ea2->disp != 0) || store->ea2->base == x || store->ea2->base == 1) return;
  for (r = find_next_psd_record(node, store); r && seen != 3; r = find_next_psd_record(node, r)) {
    int k;
    if (r == add) continue;
    if (r->op == OP_CALL || r->op == OP_JSR || r->op == OP_BSR || r->op == OP_BSRF) break;
    compute_record_register_masks(r);
    for (k = 0; k < 2; k++) {
      uint m = g_reg_mask_table[k ? 1 : x];
      if (seen & 1 << k) continue;
      if ((r->op == OP_MOV || r->op == OP_MOVI || r->op == OP_EXTS || r->op == OP_EXTU) && (r->ea2->type & 0x1f) == 1 && r->ea2->base == (k ? 1 : x) && r->ea1->base != (k ? 1 : x)) { seen |= 1 << k; continue; }
      if (g_rec_use_mask_lo & m) return;
      if (g_rec_def_mask_lo & m) seen |= 1 << k;
    }
  }
  load->ea2->base = 1; store->ea1->base = 1;
}
// entry: 004120d0
'''),
    ('shcpep','form_predecrement_postincrement_addressing','  cur_rec = node->psd;\n','  if (old_setting("PEP_OLD_COPY") & 1) for (cur_rec = node->psd; cur_rec; cur_rec = find_next_psd_record(node, cur_rec))\n    if (cur_rec->op == OP_MOV && (cur_rec->ea1->type & 0x1f) == 4 && (cur_rec->ea2->type & 0x1f) == 1 && cur_rec->ea1->base != 15) old_copy(node, cur_rec, (psd *)0x0);\n  cur_rec = node->psd;\n'),
    # 2: a load from the stack isn't a use of the register it loads, so `mov #1,r3; mov r3,r0` before one is `mov #1,r0`
    ('shcpep','retarget_result_to_copy_destination','(dst_reg = register_referenced_between(node,start,to,dst_reg), dst_reg == \'\\0\')','(dst_reg = register_referenced_between(node,start,old_setting("PEP_OLD_COPY") & 2 && to->op == OP_MOV_LOC && find_previous_old(node,to) && find_previous_old(node,to) != start ? find_previous_old(node,to) : to,dst_reg), dst_reg == \'\\0\')'),
    ('shcpep','retarget_result_to_copy_destination','int __cdecl retarget_result_to_copy_destination(code_node *node)','static psd *find_previous_old(code_node *node, psd *rec) {\n  psd *p = node->psd, *n;\n  while (p && (n = find_next_psd_record(node, p)) != rec) p = n;\n  return p;\n}\nint __cdecl retarget_result_to_copy_destination(code_node *node)'),
    # PEP_OLD_COPY 32: a pointer loaded from the stack to r0 and copied to have a number added stays in r0
    ('shcpep','retarget_result_to_copy_destination','// entry: ',"""static int old_base(code_node *node, psd *rec, psd *copy) {
  psd *p = copy; int reg = copy->ea2->base;
  if (!(old_setting("PEP_OLD_COPY") & 32) || rec->op != OP_MOV_LOC || (rec->flg & 3) != 2 || rec->ea2->base != 0) return 0;
  while ((p = find_next_psd_record(node, p)) != 0) {
    if (p->op == OP_ADD && (p->ea1->type & 0x1f) == 7 && (p->ea2->type & 0x1f) == 1 && p->ea2->base == reg) return 1;
    if (operand_uses_register(p, reg, 1) || operand_uses_register(p, reg, 2) || record_changes_register(p, reg)) return 0;
  }
  return 0;
}
// entry: """),
    ('shcpep','retarget_result_to_copy_destination',"          if ((uVar2 == '\\0') &&\n","          if ((uVar2 == '\\0') && !old_base(node, rec, start) &&\n"),
    # PEP_OLD_MERGE: blocks are joined again after the jumps to jumps are shortened, so the slot of the second one's jump is filled
    # 8: then the result of a call or a sum goes straight to where its copy goes, once more in every block
    # PEP_NO_THREAD 32: a branch to a test that was just made isn't sent past it, as with 4, but a branch to a lone jump is sent on
    ('shcpep','remove_target_prefix_executed_by_preds',"if ((result != '\\x02') || (pep_no_thread() & 4) ||","if ((result != '\\x02') || (pep_no_thread() & 4) || (pep_no_thread() & 32 && local_14->op != OP_JUMP) ||"),
    # PEP_OLD_FOLD=1: `add #4,r2; mov.l @r2,r1` is joined to `mov.l @(4,r2),r1` also where r2 is loaded from the stack next. 5.0 counts
    # that load as a use of r2
    ('shcpep','fold_address_add_into_following_load','uVar1 = register_referenced_between(node,rec,to,reg), uVar1 != \'\\0\'','uVar1 = loaded_anew(node,rec,to,reg) ? 0 : register_referenced_between(node,rec,to,reg), uVar1 != \'\\0\''),
    ('shcpep','fold_address_add_into_following_load','// entry: ',"""static int loaded_anew(code_node *node, psd *from, psd *to, uchar reg) {
  if (!old_setting("PEP_OLD_FOLD") || to->op != OP_MOV_LOC || !to->ea1 || !to->ea2 || (to->ea1->type & 0x1f) == 1 || (to->ea2->type & 0x1f) != 1) return 0;
  while ((from = find_next_psd_record(node, from)) && from != to)
    if (operand_uses_register(from, reg, 1) || operand_uses_register(from, reg, 2)) return 0;
  return from == to;
}
// entry: """),
    ('shcpep','optimize_current_node_list','    PEPPOST(5, optimize_flow_graph());\n','    if (old_setting("PEP_OLD_JUMP") & 16384) { extern void old_emptied_cases(void); old_emptied_cases(); }\n    PEPPOST(5, optimize_flow_graph());\n    if (old_setting("PEP_OLD_MERGE") & 2) delete_dead_labels_from_node_list();\n    if (old_setting("PEP_OLD_JUMP") & 256) { extern int old_last_branches; symbol *y;\n      old_last_branches = 1;\n      for (pcVar1 = g_current_node_list; pcVar1 != (code_node *)0x0; pcVar1 = pcVar1->next_block) if (pcVar1->labno) {\n        for (y = g_symbol_hash[pcVar1->labno % 0x3fd]; y && y->number != pcVar1->labno; y = y->hash_next);\n        if (y && y->label_psd && y->label_psd->op == OP_LABEL) delete_branch_to_next_label(y->label_psd); }\n      old_last_branches = 0; }\n    if (old_setting("PEP_OLD_JUMP") & 2048) { extern void old_idle_cases(void); old_idle_cases(); }\n    if (old_setting("PEP_OLD_MERGE") & 1) merge_fallthrough_blocks_and_drop_unused_labels();\n    if (old_setting("PEP_OLD_MERGE") & 8) for (pcVar1 = g_current_node_list; pcVar1 != (code_node *)0x0; pcVar1 = pcVar1->next_block) retarget_result_to_copy_destination(pcVar1);\n'),
    # PEP_OLD_SLOT 8: a jump to where the equal ends of two blocks were joined, and that begins with @(r0,rN): if r0 has held its constant for
    # longer, the second load of it goes, and the slot stays empty; 16: only if it is a constant from the pool, else what is before it goes there
    ('shcpep','fill_branch_delay_slots',"""        slot_rec = find_previous_slot_candidate(list,slot_rec);
        if (slot_rec == (psd *)0x0) goto LAB_00415c97;""",
     """        if (old_setting("PEP_OLD_SLOT") & 8 && op == OP_JUMP) {
          int held = old_r0_held(list,rec,slot_rec);
          if (held == 1) goto LAB_00415c97;
          if (held == 2) slot_rec = find_previous_psd_record(list,rec); }
        slot_rec = find_previous_slot_candidate(list,slot_rec);
        if (slot_rec == (psd *)0x0) goto LAB_00415c97;"""),
    ('shcpep','fill_branch_delay_slots',"""static void old_const_first(code_node *n) {""",
     """int pep_xj_label_was_made(short);
static int old_uses_r0(ea *e) { return e != (ea *)0x0 && (e->type & 0x1f) == 9; }
static int old_r0_held(code_node *list, psd *jump, psd *last) {
  code_node *n; psd *r; short lab;
  if (jump->ea1 == (ea *)0x0 || jump->ea1->labels == (label_ref *)0x0 || !pep_xj_label_was_made(lab = jump->ea1->labels->labno1)) return 0;
  for (n = g_current_node_list; n != (code_node *)0x0 && n->labno != lab; n = n->next_block);
  if (n == (code_node *)0x0) return 0;
  for (r = n->psd; r != (psd *)0x0 && r->op == OP_LABEL; r = find_next_psd_record(n,r));
  if (r == (psd *)0x0 || r->op != OP_MOV) return 0;
  if (getenv("PEP_R0_LOG")) fprintf(stderr, "joined: %x %x last %d\\n", r->ea1 ? r->ea1->type : 0, r->ea2 ? r->ea2->type : 0, last ? old_imm(last) : -9);
  if (!old_uses_r0(r->ea1) && !old_uses_r0(r->ea2) || last == (psd *)0x0) return 0;
  if (old_imm(last) != 0) {
    if (last->op == OP_ADD && last->ea2 && (last->ea2->type & 0x1f) == 1 && last->ea2->base == 0) return 0;    /* made from another constant just now */
    if (old_setting("PEP_OLD_SLOT") & 16) for (r = last; r != (psd *)0x0; r = find_previous_psd_record(list,r)) if (old_imm(r) == 0) return r->ea1->disp != (int)(signed char)r->ea1->disp;
    return 1; }
  for (r = find_previous_psd_record(list,last); r != (psd *)0x0; r = find_previous_psd_record(list,r)) {
    if (old_imm(r) == 0) { if (r->ea1->disp != last->ea1->disp) return 0;
      delete_psd_record(last); return old_setting("PEP_OLD_SLOT") & 16 && r->ea1->disp == (int)(signed char)r->ea1->disp ? 2 : 1; }
    if (r->ea2 != (ea *)0x0 && (r->ea2->type & 0x1f) == 1 && r->ea2->base == 0 || r->op == OP_CALL || r->op == OP_JSR || r->op == OP_BSR || r->op == OP_LABEL) return 0;
  }
  return 0;
}
static void old_const_first(code_node *n) {"""),
    # 32: a constant that stands last in its block is made from the one before it as well, `add #2,r0`, unless it is the same one
    ('shcpep','rewrite_next_movi_of_register','      if ((next_movi->op == OP_MOVI) &&','      if ((next_movi->op == OP_MOVI) && !(old_setting("PEP_OLD_SLOT") & 32 && !next_movi->ea1->labels && !movi->ea1->labels && next_movi->ea1->disp != movi->ea1->disp) &&'),
    # PEP_OLD_LEAVE: freeing the stack frame uses r15 only, not all memory, so a store may go behind the rts after it
    ('shcpep','add_epilogue_register_masks','      g_branch_defs_hi = g_branch_defs_hi | g_reg_mask_table[0x7f];\n      g_branch_uses_hi = g_branch_uses_hi | g_reg_mask_table[0x7f];\n','      if (old_setting("PEP_OLD_LEAVE") == 0) {\n      g_branch_defs_hi = g_branch_defs_hi | g_reg_mask_table[0x7f];\n      g_branch_uses_hi = g_branch_uses_hi | g_reg_mask_table[0x7f]; }\n'),
    # GEN_OLD_JUMPREG: the register kept for a jump that may turn out too far for bra doesn't count as the one chosen last. 1: the jump over
    # an else; 2: into a for; 4: back in one without a test; 8: into a while; 16: continue, goto and break;
    # 256 times these: it counts, but is chosen as if none had been before; 16384: so it does in front of a switch; 32768: and behind one
    ('shcgen','choose_general_register','// entry: 0041fa30\n','extern short __cdecl choose_general_register(ushort excluded,ushort preferred,char ascending);\nint jump_register(int bit) {\n  char last = g_last_chosen_reg; int reg;\n  if (old_setting("GEN_OLD_JUMPREG") & bit << 8) g_last_chosen_reg = -1;\n  reg = choose_general_register(0,0,0);\n  if (old_setting("GEN_OLD_JUMPREG") & bit) g_last_chosen_reg = last;\n  return reg;\n}\n'),
    ('shcgen','generate_if_statement',"reg = choose_general_register(0,0,'\\0');",'reg = jump_register(1);'),
    ('shcgen','generate_for_statement',"  sVar1 = make_new_label_number();\n  sVar2 = choose_general_register(0,0,'\\0');",'  sVar1 = make_new_label_number();\n  sVar2 = jump_register(2);'),
    ('shcgen','generate_for_statement',"    sVar1 = choose_general_register(0,0,'\\0');",'    sVar1 = jump_register(4);'),
    ('shcgen','generate_while_statement',"sVar1 = choose_general_register(0,0,'\\0');",'sVar1 = jump_register(8);'),
    ('shcgen','gen_continue_statement',"reg = choose_general_register(0,0,'\\0');",'reg = jump_register(16);'),
    ('shcgen','gen_goto_statement',"sVar1 = choose_general_register(0,0,'\\0');",'sVar1 = jump_register(16);'),
    ('shcgen','gen_break_statement',"reg = choose_general_register(0,0,'\\0');",'reg = jump_register(16);'),
    # 32: nor does that count as the register chosen last; 64: nor does the one kept for a bt or bf that may turn out too far
    ('shcgen','prepare_comparison_node','    if (OR_LEFT_KEEP(node)) {\n','    if (OR_LEFT_KEEP(node) || old_setting("GEN_OLD_PICK") & 64) {\n'),
    # GEN_OLD_LAST, the register for the address of a global: 1: for a store it is chosen as if none had been chosen before; 2: it doesn't
    # count as the one chosen last; 4, 8: the same for a load
    ('shcgen','choose_move_entry_register','      reg = choose_general_register(avoid_mask,reg,cVar1);\n','      { char last = g_last_chosen_reg;\n      if (old_setting("GEN_OLD_LAST") & 1) g_last_chosen_reg = -1;\n      reg = choose_general_register(avoid_mask,reg,cVar1);\n      if (old_setting("GEN_OLD_LAST") & 2) g_last_chosen_reg = last; }\n'),
    # MDL_OLD_GCSE, a value computed before in another block is computed again: 1: the value of a global; 2, 4, 8: what the operators of
    # the classes 4, 8, 16 give
    ('shcmdl','cse_global_tree',"    has_temp = tree_has_temp_id(node);\n",
     """    { int old = old_setting("MDL_OLD_GCSE");
      if (node->op == IL_ID ? old & 1 : op_class == 4 ? old & 2 : op_class == 8 ? old & 4 : old & 8) return node; }
    has_temp = tree_has_temp_id(node);\n"""),
    # MDL_OLD_ONCE=2: a loop of two or three rounds that's written out isn't a loop any more: 5.0 notes that one round is left and forgets it at once
    ('shcmdl','unroll_counted_loops','  lp->repet = 1;\n  return;\n}','  lp->repet = 1;\n  if (old_setting("MDL_OLD_ONCE") & 2 && lp->node->flag2 & 0x2000 && !(lp->flag & 0x1000)) {\n    il_node *old_body = lp->node->child;\n    if (lp->node->op == IL_FOR) old_body = old_body->next;\n    replace_and_free_node(lp->node, copy_tree(0, old_body));\n    old_taken_out = 1;\n  }\n  return;\n}'),
    ('shcmdl','unroll_counted_loops','int __cdecl unroll_counted_loops(','int old_taken_out;\nint __cdecl unroll_counted_loops('),
    ('shcmdl','optimize_function','      unroll_counted_loops(g_loop_tree);\n','      old_taken_out = 0;\n      unroll_counted_loops(g_loop_tree);\n'),
    ('shcmdl','optimize_function','  mdl_gcse_unrolled = 0;\n','  old_taken_out = 0;\n  mdl_gcse_unrolled = 0;\n'),
    ('shcmdl','optimize_function',"int __cdecl optimize_function(","extern int old_taken_out;\nint __cdecl optimize_function("),
    ('shcmdl','optimize_function',"    g_loops_flattened = '\\0';\n","    g_loops_flattened = old_taken_out;\n"),
    # MDL_NO: optimiser passes left out. 1 tail calls, 2 the step of a do loop's test, 4 and 8 loop invariants before and after, 16 induction,
    # 32 loops turned round, 64 loops run once, 128 common code, 256 sharing in a block, 512 for to do, 1024 dt, 2048 dead stores, 4096 sharing
    # across blocks
    ('shcmdl','optimize_function','optimize_tail_calls();\n','if (!(old_setting("MDL_NO") & 1)) optimize_tail_calls();\n'),
    ('shcmdl','optimize_function','move_increment_out_of_do_test(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 2)) move_increment_out_of_do_test(g_loop_tree);\n'),
    ('shcmdl','optimize_function','g_licm_pass = 0;\n    hoist_loop_invariants(g_loop_tree);\n','g_licm_pass = 0;\n    if (!(old_setting("MDL_NO") & 4)) hoist_loop_invariants(g_loop_tree);\n'),
    ('shcmdl','optimize_function','g_licm_pass = 1;\n    hoist_loop_invariants(g_loop_tree);\n','g_licm_pass = 1;\n    if (!(old_setting("MDL_NO") & 8)) hoist_loop_invariants(g_loop_tree);\n'),
    ('shcmdl','optimize_function','optimize_loop_induction(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 16)) optimize_loop_induction(g_loop_tree);\n'),
    ('shcmdl','optimize_function','select_loops_to_invert(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 32)) select_loops_to_invert(g_loop_tree);\n'),
    ('shcmdl','optimize_function','flatten_single_trip_loops(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 64)) flatten_single_trip_loops(g_loop_tree);\n'),
    ('shcmdl','optimize_function','merge_common_code();\n','if (!(old_setting("MDL_NO") & 128)) merge_common_code();\n'),
    ('shcmdl','optimize_function','  common_subexpression_elimination();\n','  if (!(old_setting("MDL_NO") & 256)) common_subexpression_elimination();\n'),
    ('shcmdl','optimize_function','convert_for_loops_to_do(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 512)) convert_for_loops_to_do(g_loop_tree);\n'),
    ('shcmdl','optimize_function','find_dt_opt_loops(g_loop_tree);\n','if (!(old_setting("MDL_NO") & 1024)) find_dt_opt_loops(g_loop_tree);\n'),
    ('shcmdl','optimize_function','  }\n  while (eliminate_dead_stores(), g','  }\n  while ((old_setting("MDL_NO") & 2048 ? (void)(g_tree_changed = 0) : (void)eliminate_dead_stores()), g'),
    ('shcmdl','optimize_function','  count_global_expressions();\n','  if (!(old_setting("MDL_NO") & 4096)) count_global_expressions();\n'),
    # MDL_OLD_DOWN, a loop of which two rounds are written out: 1: with i >= 0 it keeps its test at the end and a jump to it; 2: with any number; but not with one that was turned to count down to 0;
    # 4: and with a pointer, if its rounds were counted before they were written out
    # 8: with a number of rounds that 2 and 3 don't divide, 16: a loop of ten statements and more, which aren't written out
    ('shcmdl','unroll_counted_loops','    if ((trips & 1) != 0) goto LAB_00411c0e;','    if ((trips & 1) != 0) { if (old_setting("MDL_OLD_DOWN") & 8) lp->node->flag2 |= 0x1000; goto LAB_00411c0e; }'),
    ('shcmdl','unroll_counted_loops','  if (9 < nstmts) {\n','  if (9 < nstmts) {\n    if (old_setting("MDL_OLD_DOWN") & 16) lp->node->flag2 |= 0x1000;\n'),
    # 32: one whose body has branches, which isn't written out either, unless it holds another loop or its counter is a short; 64: one with a switch in it, whose rounds aren't counted
    ('shcmdl','unroll_counted_loops','  flags = lp->flag;\n','  flags = lp->flag;\n  if (lp->start->bn_next != lp->exit && lp->repet != 0 && !(lp->child && lp->child->node->op != IL_DO) && lp->node->op == IL_FOR && lp->node->child->next->next->next->child &&\n      lp->node->child->next->next->next->child->op == IL_ID && old_setting("MDL_OLD_DOWN") & 32) lp->node->flag2 |= 0x1000;\n'),
    ('shcmdl','unroll_counted_loops','  copy_loop_body_blocks(lp,copies);\n','  copy_loop_body_blocks(lp,copies);\n  lp->node->flag2 |= 0x2000;\n'),
    ('shcmdl','select_loops_to_invert',"               (expr->op == IL_CONST)) {\n","               (expr->op == IL_CONST)) {\n              if (expr->op == IL_CONST && lhs->op == IL_ID && (lp->node->flag2 & 0x4000) && (old_setting(\"MDL_OLD_DOWN\") & 2 && expr->parent->op != IL_NE || old_setting(\"MDL_OLD_DOWN\") & 1 && expr->parent->op == IL_GE)) return;\n"),
    # 128: with a switch and a break out of the loop the test is made in front too, and stays there though it's 1 < 4: the constant counts as a use like any other
    ('shcmdl','invert_loop_to_guarded_do','  insert_parent(stmt,parent);\n','  if (lp->flag & 0x4000) parent->flag2 |= 0x800;\n  insert_parent(stmt,parent);\n'),
    ('shcmdl','prepare_register_allocation','        *flag_ptr = *flag_ptr | 0x200;\n','        if (old_setting("MDL_OLD_DOWN") & 128 && stmt->node->op == IL_CONST && stmt->node->parent && stmt->node->parent->op == IL_IF && stmt->node->parent->flag2 & 0x800) flag_ptr = &stmt->node->parent->flag;\n        *flag_ptr = *flag_ptr | 0x200;\n'),
    ('shcmdl','select_loops_to_invert','          if (((lhs->type & 0xf8) == 0x30) ||','          if (expr->op == IL_CONST && lhs->op == IL_ID && lp->flag & 0x4000 && old_setting("MDL_OLD_DOWN") & 64 && !(lp->flag & 0x10 && old_setting("MDL_OLD_DOWN") & 128) && lp->node->op == IL_FOR && expr->parent->op != IL_GE) return;\n          if (((lhs->type & 0xf8) == 0x30) ||'),
    # MDL_OLD_IV 65536: the start of a stepped address of a table, `table + 0`, keeps its 0; 131072: only where the loop's body has branches
    ('shcmdl','reduce_induction_variable','    flag_byte = (byte *)((int)&temp_assign->flag + 1);\n','    flag_byte = (byte *)((int)&temp_assign->flag + 1);\n    if (use_size == 8 && (old_setting("MDL_OLD_IV") & 65536 || old_setting("MDL_OLD_IV") & 131072 && g_cur_loop->start->bn_next != g_cur_loop->exit && g_cur_loop->node->op == IL_FOR)) node->flag2 |= 0x1000;\n'),
    ('shcmdl','reassociate_expression','  parent_op = expr->parent->op;\n','  parent_op = expr->parent->op;\n  if (expr->op == IL_ADD && expr->flag2 & 0x1000 && parent_op == IL_ASSIGN && old_setting("MDL_OLD_IV") & 196608 && (expr->child->op != IL_CONST || expr->child->val == 0)) return expr;\n'),
    ('shcmdl','is_immediate_operand','  result = 0;\n  switch(op->op) {\n','  result = 0;\n  if (op->op == IL_ADD && op->flag2 & 0x1000 && value == 0 && op->parent && op->parent->op == IL_ASSIGN && old_setting("MDL_OLD_IV") & 196608) return 0;\n  switch(op->op) {\n'),
    ('shcmdl','simplify_add','  is_const = is_const_value(node->child,0,node->type);\n','  if (node->flag2 & 0x1000 && node->parent && node->parent->op == IL_ASSIGN && old_setting("MDL_OLD_IV") & 196608) return node;\n  is_const = is_const_value(node->child,0,node->type);\n'),
    # MDL_OLD_GT=1 (2: not in a loop's test): `x > -1` becomes `x >= 0`, and that 0 is a constant like any other: with a 0 in a register it's `cmp/ge`, not `cmp/pz`
    ('shcmdl','simplify_relational',"  if ((rhs->op == IL_CONST) && (((rhs->type & 0xe0) == 0 || ((rhs->type & 0xf8) == 0x40)))) {\n","""  if (old_setting("MDL_OLD_GT") && node->op == IL_GT && (node->type & 4) == 0 && rhs->op == IL_CONST && (rhs->type & 0xe4) == 0 && rhs->val == -1 && !(old_setting("MDL_OLD_GT") & 2 && node->parent && (node->parent->op == IL_FOR || node->parent->op == IL_WHILE || node->parent->op == IL_DO))) {
    node->op = IL_GE; rhs->val = 0; rhs->flag2 |= 0x4000;
  }
  if ((rhs->op == IL_CONST) && (((rhs->type & 0xe0) == 0 || ((rhs->type & 0xf8) == 0x40)))) {
"""),
    ('shcmdl','is_immediate_operand',"    if (((op->type & 4) == 0) && (value == 0)) {","    if (((op->type & 4) == 0) && (value == 0) && !(op->op == IL_GE && op->child->next->op == IL_CONST && op->child->next->flag2 & 0x4000)) {"),
    # MDL_OLD_IMM 1048576: 0 is put into the comparison of unsigned numbers too (i = 0; i < n); 2097152: only in the test a loop that was turned begins with
    ('shcmdl','is_immediate_operand','  case IL_GE:\n    if (value == 0 && (op->type & 4) == 0','  case IL_GE:\n    if (value == 0 && (nth_operand(operand_no,op)->type & 0xe4) == 4 && (old_setting("MDL_OLD_IMM") & 1048576 || old_setting("MDL_OLD_IMM") & 2097152 && op->parent && op->parent->op == IL_IF)) return 1;\n    if (value == 0 && (op->type & 4) == 0'),
    # MDL_OLD_TEST: the test of a loop that is made over to its stepped address is not looked at for numbers too large for their type:
    # with `i > -1` and an index of a byte the end is `table + 0xf4`. 1: signs, 2: sizes
    ('shcmdl','fold_and_check_overflow','    fold_constants(node);\n    return result;\n','    fold_constants(node);\n    if (old_setting("MDL_OLD_TEST") & 1) return 0;\n    return result;\n'),
    ('shcmdl','fold_and_check_overflow','    if (result != 0) {\n      free_tree(piVar1);','    if (old_setting("MDL_OLD_TEST") & 2) result = 0;\n    if (result != 0) {\n      free_tree(piVar1);'),
    # MDL_LEAVES, MDL_USES: how many different expressions a routine, and uses of them, may have; with more it isn't optimised at all.
    # Version 5.0's own limits: 2048 and 512
    ('shcmdl','new_leaf',"if (0x800 < g_leaf_count) {","if (0x800 < g_leaf_count || old_setting(\"MDL_LEAVES\") && old_setting(\"MDL_LEAVES\") < g_leaf_count) {"),
    ('shcmdl','new_temporary_leaf',"if (0x7ff < g_leaf_count) {","if (0x7ff < g_leaf_count || old_setting(\"MDL_LEAVES\") && old_setting(\"MDL_LEAVES\") < g_leaf_count) {"),
    ('shcmdl','record_block_use',"    if (0x1ff < g_use_count) {","    if (0x1ff < g_use_count || old_setting(\"MDL_USES\") && old_setting(\"MDL_USES\") < g_use_count) {"),
    # MDL_SIZE_LOG=file (in the environment): a line for each routine: how many it had
    ('shcmdl','optimize_function',"  g_suppress_no_effect_warning = '\\0';\n","""  if (getenv("MDL_SIZE_LOG")) {
    extern FILE *fopen(const char*,const char*); extern int fprintf(FILE*,const char*,...); extern int fclose(FILE*);
    FILE *f = fopen(getenv("MDL_SIZE_LOG"), "a");
    if (f) { fprintf(f, "%s %d\\n", g_symtab[g_func_node->symx].name, (int)g_leaf_count); fclose(f); }
  }
  g_suppress_no_effect_warning = '\\0';
"""),
    # MDL_OLD_TURN, the most nodes a loop may have to be turned round (its test at the end, and once more in front); 0: any
    ('shcmdl','select_loops_to_invert',"    LOOP_LOG(lp);\n",
     """    LOOP_LOG(lp); int nodes = 0;
    if (old_setting("MDL_OLD_TURN")) {
      il_node *root = lp->node, *at = root->child; int size = 0;
      while (at) {
        size++;
        if (at->child) { at = at->child; continue; }
        while (at != root && !at->next) at = at->parent;
        if (at == root) break;
        at = at->next;
      }
      if (getenv("PHASE_LOG")) { FILE *f = fopen(getenv("PHASE_LOG"), "a"); if (f) { fprintf(f, "loop of %d\\n", size); fclose(f); } }
      if (size > old_setting("MDL_OLD_TURN")) return;
      nodes = size;
    }
"""),
    # MDL_OLD_TURNS, the same for a loop with this kind of test, all 0: none: 8: a variable against something else than a variable or a number;
    # 16: something else than a variable; 1: two variables; 2, 4: no comparison, a floating one. The most nodes, and 65536 times those kinds
    ('shcmdl','select_loops_to_invert',"if (LOOP_SPEED(2)) {","if (LOOP_SPEED(2) && !(old_setting(\"MDL_OLD_TURNS\") >> 16 & 2 && nodes > (old_setting(\"MDL_OLD_TURNS\") & 65535))) {"),
    ('shcmdl','select_loops_to_invert',"if (LOOP_SPEED(8)) {","if (LOOP_SPEED(8) && !(old_setting(\"MDL_OLD_TURNS\") >> 16 & 8 && nodes > (old_setting(\"MDL_OLD_TURNS\") & 65535))) {"),
    ('shcmdl','select_loops_to_invert',"if (LOOP_SPEED(16)) {","if (LOOP_SPEED(16) && !(old_setting(\"MDL_OLD_TURNS\") >> 16 & 16 && nodes > (old_setting(\"MDL_OLD_TURNS\") & 65535))) {"),
    ('shcmdl','select_loops_to_invert',"              LOOP_INVERT(lp);\n              return;\n            }\n            if (LOOP","              if (expr->op == IL_ID && lhs->op == IL_ID && old_setting(\"MDL_OLD_TURNS\") >> 16 & 1 && nodes > (old_setting(\"MDL_OLD_TURNS\") & 65535)) return;\n              LOOP_INVERT(lp);\n              return;\n            }\n            if (LOOP"),
    # MDL_OLD_ADDR: a variable's address doesn't change in a loop, though the variable does: it's taken once, in front of the loop.
    # 1: where it is given to a variable; 2: where it is part of an expression; 4: as an argument
    ('shcmdl','hoist_invariants_in_tree',"  switch(node->op) {\n",
     """  if (old_setting("MDL_OLD_ADDR") && g_licm_pass && node->op == IL_AMPER && node->child->op == IL_ID && node->parent &&
      (node->parent->op == IL_ASSIGN ? old_setting("MDL_OLD_ADDR") & 1 && node->parent->child != node && node->parent->child->op == IL_ID :
       (node->parent->op & IL_NON_F0) == IL_CALL ? old_setting("MDL_OLD_ADDR") & 4 : old_setting("MDL_OLD_ADDR") & 2)) {
    lp = g_cur_loop;
    while (lp->fath != (loop *)0x0 && lp->fath->fath != (loop *)0x0) lp = lp->fath;
    node->invno = (char)lp->lpnumber;
    goto LAB_00411315;
  }
  switch(node->op) {
"""),
    # MDL_OLD_IV 2048: an element's address is stepped only in a table with a name, or at a fixed address, not in one that a variable points to
    # MDL_OLD_IV: 1: an expression of a loop's counter stops being one where the counter, a char or short, is extended. 2: a counter is 32 bits
    # 524288: 1 isn't for a loop that counts down
    ('shcmdl','scan_derived_induction_expr',"    if ((rank == '\\x03') || (child_rank < rank)) {\n",
     "    if (old_setting(\"MDL_OLD_IV\") & 1 && child_rank < rank && !(old_setting(\"MDL_OLD_IV\") & 524288 && g_cur_loop->lstep < 0)) { node->ivno = 0; return; }\n    if ((rank == '\\x03') || (child_rank < rank)) {\n"),
    ('shcmdl','find_basic_induction_vars',"    if ((kind != 0x28) && (kind != 0x30)) {\n",
     "    if ((kind != 0x28) && (kind != 0x30) && !(old_setting(\"MDL_OLD_IV\") & 2 && kind < 0x10)) {\n"),
    # 4: i * 4 (an array's index) isn't stepped, i << 2 is. 8: only in a loop whose number of rounds is known. 16: no address is stepped.
    # 32: i * size that two uses share is stepped after all, if the loop counts down. 64: 4 is only for a size that is a power of two. 128: 4 isn't for loops that count down
    # 262144: nothing is stepped in a loop whose limit isn't a number from the start (MDL_OLD_RUNS marks the others)
    ('shcmdl','scan_derived_induction_expr',"  operand = node->child->next;\n  if ((operand->op == IL_CONST)",
     "  if ((old_setting(\"MDL_OLD_IV\") & 4) && !(old_setting(\"MDL_OLD_IV\") & 32768 && old_signed(node)) && !(old_setting(\"MDL_OLD_IV\") & 512 && g_iv_cur_block != g_cur_loop->start && !g_cur_loop->child && !(g_cur_loop->flag & 0x10)) && !((old_setting(\"MDL_OLD_IV\") & 64 && node->op == IL_MUL && node->child->next->op == IL_CONST && (node->child->next->val & node->child->next->val - 1) || old_setting(\"MDL_OLD_IV\") & 128 && g_cur_loop->lstep < 0)) && !((old_setting(\"MDL_OLD_IV\") & 32) && g_cur_loop->lstep < 0 && node->parent && node->parent->op == IL_ASSIGN && node->parent->child != node)) return;\n  operand = node->child->next;\n  if ((operand->op == IL_CONST)"),
    ('shcmdl','scan_derived_induction_expr',"  first_ivno = operand->ivno;\n","  if (old_setting(\"MDL_OLD_IV\") & 16 && ty >= 0x40) return;\n  if (old_setting(\"MDL_OLD_IV\") & 1024 && ty >= 0x40 && (old_reads_memory(operand) || old_reads_memory(operand->next))) return;\n  if (old_setting(\"MDL_OLD_IV\") & 2048 && (ty >= 0x40 || old_setting(\"MDL_OLD_IV\") & 8192 && old_was_address(operand->ivno ? operand->next : operand)) && !(old_setting(\"MDL_OLD_IV\") & 4096 && (operand->ivno ? operand->next : operand)->op == IL_ID) && old_in_variable(operand->ivno ? operand->next : operand)) return;\n  first_ivno = operand->ivno;\n"),
    # MDL_OLD_INDEX=1: a small table's offset is made a char or a short only after the loops' values that are stepped were found, which need it whole, but not in a loop that counts down
    # 2: a table that is part of what a variable points to keeps its char, and that is stepped
    ('shcmdl','optimize_array_index','// entry: ',"""int old_index_n;
il_node *old_index_at[400];
uchar old_index_to[400];
static int old_index_variable(il_node *n) {
  il_node *c;
  if (n->op == IL_ID && (n->type & 0xe0) == 0x40 && (n->symx < 0 || (g_symtab[n->symx].sclass > 4 && g_symtab[n->symx].sclass < 9))) return 1;
  if ((n->op == IL_ASTER || n->op == IL_QUALIFY) && (n->type & 0xe0) == 0x40) return 0;  /* a pointer that is read from memory */
  for (c = n->child; c; c = c->next) if (old_index_variable(c)) return 1;
  return 0;
}
/* 2: is the table part of what a variable points to? */
static int old_index_by_pointer(il_node *n) {
  il_node *p, *c;
  for (p = n->parent; p && (p->op == IL_CAST || p->op == IL_ADD || p->op == IL_ASSIGN && p->child->op == IL_ID && p->child->symx < 0); n = p, p = p->parent)
    for (c = p->child; c; c = c->next) if (c != n && old_index_variable(c)) return 1;
  return 0;
}
/* whole: the offsets that were made narrow are long again; else back to what they were */
void old_index_set(il_node *n, int whole) {
  il_node *c; uchar from, to; int i;
  for (c = n->child; c; c = c->next) old_index_set(c, whole);
  if (n->op != IL_MUL || n->child->next->op != IL_CONST || n->child->op != IL_CAST) return;
  if (whole) {
    if ((n->type & 0xfc) > 0xc || old_index_n == 400) return;
    if (old_setting("MDL_OLD_INDEX") & 2 && old_index_by_pointer(n)) return;
    i = old_index_n++; old_index_at[i] = n; old_index_to[i] = n->type;
  } else for (i = 0; i < old_index_n && old_index_at[i] != n; i++) ;
  if (i == old_index_n) return;
  from = whole ? old_index_to[i] : 0x1c; to = whole ? 0x1c : old_index_to[i];
  if ((n->type & 0xfc) != (from & 0xfc) || (n->child->type & 0xfc) != (from & 0xfc)) return;
  n->type = n->child->type = n->child->next->type = to;
  convert_constant(to, from, (uint *)&n->child->next->val, (uint *)&n->child->next->val);
}
// entry: """),
    ('shcmdl','optimize_function','// entry: ',"""extern int old_index_n;
void old_index_set(il_node *n, int whole);
static void old_index_all(int whole) {
  bblock *b; node_list *l;
  for (b = g_f_chain->f_next; b; b = b->f_next) if (!whole || b->lptbl && b->lptbl->lstep >= 0) for (l = b->ilnode; l; l = l->next) old_index_set(l->node, whole);
}
// entry: """),
    ('shcmdl','optimize_function','  mdl_gcse_unrolled = 0;\n','  mdl_gcse_unrolled = 0;\n  old_index_n = 0;\n'),
    ('shcmdl','optimize_function','    if (!(old_setting("MDL_NO") & 16)) optimize_loop_induction(g_loop_tree);\n','    if (old_setting("MDL_OLD_INDEX")) old_index_all(1);\n    if (!(old_setting("MDL_NO") & 16)) optimize_loop_induction(g_loop_tree);\n    if (old_setting("MDL_OLD_INDEX")) old_index_all(0);\n'),
    # 8192: 2048 is for a table that a pointer in memory leads to as well, which is added as a number. 16384: the loop's test stays one of the counter,
    # unless an address can take its place. 32768: 4 is only for a counter without a sign
    ('shcmdl','reduce_induction_variable','IV_TEST_USE(use_size, test_size)','IV_TEST_USE(use_size, test_size) && !(old_setting("MDL_OLD_IV") & 16384 && use_size != 8)'),
    # 1024: an address isn't stepped if its start is read from memory. 512: 4 is only for the first block of a loop
    ('shcmdl','scan_derived_induction_expr','// entry: ','int old_reads_memory(il_node *n);\n/* is what is multiplied a variable with a sign? */\nstatic int old_signed(il_node *n) { n = n->child; return n->op == IL_CAST && (n->child->type & 4) == 0; }\n/* a pointer kept in memory, which is added as a number */\nstatic int old_was_address(il_node *n) { return (n->op == IL_ASTER || n->op == IL_QUALIFY) && (n->type & 0xe0) >= 0x40; }\n/* an address that starts from what a variable of the routine holds */\nstatic int old_in_variable(il_node *n) { il_node *c; if (n->op == IL_ID && (n->symx < 0 || (g_symtab[n->symx].sclass > 4 && g_symtab[n->symx].sclass < 9))) return 1; for (c = n->child; c; c = c->next) if (old_in_variable(c)) return 1; return 0; }\n// entry: '),
    ('shcmdl','optimize_loop_induction','// entry: ','static int old_has_star(il_node *n) { il_node *c; if (n->op == IL_ASTER) return 1; for (c = n->child; c; c = c->next) if (old_has_star(c)) return 1; return 0; }\n/* x->p is read for x->p->table, nothing is for x->table */\nint old_reads_memory(il_node *n) { il_node *c; if (n->op == IL_ASTER && ((n->type & 0xe0) != 0x60 || old_has_star(n->child))) return 1; for (c = n->child; c; c = c->next) if (old_reads_memory(c)) return 1; return 0; }\n// entry: '),
    ('shcmdl','optimize_loop_induction',"  g_cur_loop = lp;\n","  if (old_setting(\"MDL_OLD_IV\") & 8 && lp->repet <= 0) return;\n  if (old_setting(\"MDL_OLD_IV\") & 262144 && lp->node->flag2 & 0x8000) return;\n  g_cur_loop = lp;\n"),
    # MDL_OLD_ONCE: 1: nothing is taken out of a loop that runs once, `do { } while (0)`
    # MDL_OLD_SHARED=n: a temporary that only holds another one, an address kept as a number (+16: or as a pointer), needs a weight of n to get a register that must be saved; 5.0 takes 3, Panzer Dragoon 4
    # MDL_OLD_TEMP, a temporary that holds a local array's address: 1: it stays in memory when registers are handed out, 8: and in its block; 2: the
    # sum of a number and the place where it gets its value isn't shared; 16 and more: how many more uses a register of a block takes
    ('shcmdl','common_expression_to_temp','  candidate = false;\n',"""  candidate = false;
  { int old = old_setting("MDL_OLD_TEMP"); il_node *q = node->child;
    if (old & 2 && node->op == IL_ADD && q->op == IL_ASSIGN && q->child->op == IL_ID && q->child->symx < 0 && q->next && q->next->op == IL_CONST) {
      for (q = q->child->next; q->op == IL_ASTER || q->op == IL_ADD && q->child->next->op == IL_CONST; q = q->child) ;
      if (q->op == IL_ID && (q->type & 0xe0) == 0x80) return node; } }
"""),
    ('shcmdl','allocate_block_registers','(piVar4 = piVar4->cmnexp, piVar4 == (il_node *)0x0 || (piVar4->refcnt < 3))',"""(piVar4 = piVar4->cmnexp, piVar4 == (il_node *)0x0 || (piVar4->refcnt < 3 + (old_setting("MDL_OLD_TEMP") >> 4)) ||
              (old_setting("MDL_OLD_TEMP") & 8 && piVar4->op == IL_ASSIGN && piVar4->child->symx < 0 && ((assign_node = piVar4->child->next, assign_node = assign_node->op == IL_ADD && assign_node->child->next->op == IL_CONST ? assign_node->child : assign_node)->op == IL_ASTER && assign_node->child->op == IL_ID && ((assign_node->child->type & 0xe0) == 0x80 || assign_node->child->symx < 0) || assign_node->op == IL_ID && assign_node->symx < 0)))"""),
    ('shcmdl','assign_physical_registers','// entry: ','''static int old_is_copy(il_node *n) {
  if (n->op != IL_ASSIGN || n->child->op != IL_ID || n->child->symx >= 0) return 0;
  n = n->child->next; return n->op == IL_ID && n->symx < 0 && ((n->type & 0xe0) == 0 || old_setting("MDL_OLD_SHARED") & 16);
}
// entry: '''),
    ('shcmdl','assign_physical_registers','if (((*slot)->priori < SAVED_PRIORITY_MIN()) ||','if ((old_setting("MDL_OLD_TEMP") & 1 && (*slot)->set == 1 && (id_node = *(il_node **)((int)(*slot)->chain + 0x10))->op == IL_ASSIGN && id_node->child->op == IL_ID && id_node->child->symx < 0 && (id_node = id_node->child->next, id_node = id_node->op == IL_ADD && id_node->child->next->op == IL_CONST ? id_node->child : id_node)->op == IL_ASTER && id_node->child->op == IL_ID && (id_node->child->type & 0xe0) == 0x80) || ((*slot)->priori < SAVED_PRIORITY_MIN()) || ((*slot)->priori < (old_setting("MDL_OLD_SHARED") & 15) && (*slot)->set == 1 && old_is_copy(*(il_node **)((int)(*slot)->chain + 0x10))) ||'),
    ('shcmdl','hoist_loop_invariants',"  g_cur_loop = lp;\n","  if (old_setting(\"MDL_OLD_ONCE\") & 1 && lp->repet == 1) return;\n  g_cur_loop = lp;\n"),
    # GEN_OLD_SPLIT: what the condition left in the scratch registers isn't used again by 1: the second value of a ? b : c; 2: an else, or what follows an if
    ('shcgen','generate_conditional_node','  restore_register_contents();','  restore_register_contents(); if (old_setting("GEN_OLD_SPLIT") & 1) invalidate_register_contents(0xf000f);'),
    ('shcgen','generate_if_statement','    restore_register_contents();','    restore_register_contents(); if (old_setting("GEN_OLD_SPLIT") & 2) invalidate_register_contents(0xf000f);'),
    # MDL_OLD_SWITCH=1: what a switch is over is put in its place when it is a known number
    ('shcmdl','propagate_constants','(iVar1 = operand_index(node), iVar1 == 1)) || (op == IL_RETURN)) ||','(iVar1 = operand_index(node), iVar1 == 1)) || (op == IL_RETURN) || op == IL_SWITCH && old_setting("MDL_OLD_SWITCH")) ||'),
    ('shcmdl','collect_register_candidate','    if (operand->op != IL_CONST) {\n      return;\n    }\n','    if (operand->op != IL_CONST || operand->parent->op == IL_SWITCH && old_setting("MDL_OLD_SWITCH")) {\n      return;\n    }\n'),
    ('shcmdl','write_lreg_numbers','          for (piVar1 = item->node; piVar1 != (il_node *)0x0; piVar1 = piVar1->refchn) {\n            if (piVar1->op == IL_CONST) {\n','          for (piVar1 = item->node; piVar1 != (il_node *)0x0; piVar1 = piVar1->refchn) {\n            if (piVar1->op == IL_CONST && piVar1->parent->op == IL_SWITCH && old_setting("MDL_OLD_SWITCH")) continue;\n            if (piVar1->op == IL_CONST) {\n'),
    ('shcmdl','replace_with_register_temp','  if ((use->op != IL_ID) && (use->op != IL_CONST)) {\n','  if (use->op == IL_CONST && use->parent && use->parent->op == IL_SWITCH && old_setting("MDL_OLD_SWITCH")) return;\n  if ((use->op != IL_ID) && (use->op != IL_CONST)) {\n'),
    ('shcmdl','materialize_constant_lreg','// entry: ','''/* in front of a switch over a known number, not in its brackets */
static int old_before_switch(il_node *over, il_node *load, int *link) {
  il_node *sw = over->parent; int *cell;
  if (!old_setting("MDL_OLD_SWITCH") || over->op != IL_CONST || !sw || sw->op != IL_SWITCH) return 0;
  if (sw->parent->op != IL_BLOCK) wrap_in_block_pair(sw);
  insert_before(sw, load); load->flag |= 0x200;
  cell = (int *)regalloc_alloc(8); cell[0] = link[0]; cell[1] = link[1]; link[0] = (int)load; link[1] = (int)cell;
  return 1;
}
// entry: '''),
    ('shcmdl','materialize_constant_lreg','        piVar2 = (il_node *)*puVar5;\n        piVar3 = copy_tree(1,piVar2);\n','        piVar2 = (il_node *)*puVar5;\n        if (old_before_switch(piVar2, node, (int *)puVar5)) goto old_loaded;\n        piVar3 = copy_tree(1,piVar2);\n'),
    ('shcmdl','materialize_constant_lreg','      piVar3 = copy_tree(1,piVar2);\n      piVar3->op = IL_COMMA;\n      not_cond','      if (old_before_switch(piVar2, node, link)) goto old_loaded;\n      piVar3 = copy_tree(1,piVar2);\n      piVar3->op = IL_COMMA;\n      not_cond'),
    ('shcmdl','materialize_constant_lreg','  puVar5 = *(undefined4 **)((int)lr->chain + 8);\n','old_loaded:\n  puVar5 = *(undefined4 **)((int)lr->chain + 8);\n'),
    # MDL_OLD_REP: equal numbers of a block are counted by the first of them, and if that one is an immediate all are lost. 1: if it is
    # the 0 of `x->table[0]`, which is still added to the address, the next one takes its place. 2: for any number (not in Panzer Dragoon)
    ('shcmdl','collect_register_candidate','// entry: ','''static int old_is_immediate(il_node *n) {
  int r; old_group = 2; r = ARGCONST_FIT(4, n->parent, operand_index(n), n->val, 0); old_group = 0; return r;
}
static int old_takes_place(il_node *n) {
  il_node *c; int old = old_setting("MDL_OLD_REP");
  if (!old || n->op != IL_CONST || !n->parent || !n->cmnexp || n->cmnexp->op != IL_CONST) return 0;
  c = n->cmnexp;
  if (c == n || !c->parent || !(old & 2) && !(c->val == 0 && c->parent->op == IL_ADD)) return 0;
  for (; c && c != n; c = c->refchn) if (!c->parent || !old_is_immediate(c)) return 0;
  return c == n && !old_is_immediate(n);
}
// entry: '''),
    ('shcmdl','collect_register_candidate','  if (node != node->cmnexp) {\n','  if (node != node->cmnexp && !old_takes_place(node)) {\n'),
    # PEP_OLD_JUMP 2048: when two equal ends are joined, the earlier one is rid of its repeated loads of a number into r0 and the later isn't
    # yet: `case 0: x->n -= 6; break; case 6: x->n -= 30; break;` keeps a load in front of the common store
    ('shcpep','find_block_with_common_tail','// entry: ','''static void old_clean_r0(code_node *block) {
  psd *rec, *load = (psd *)0; code_node *node; int n;
  if (!(old_setting("PEP_OLD_JUMP") & 2048)) return;
  for (node = block; node; node = node->next) for (n = 0; n < 15; n++) {
    rec = node->psd + n;
    if (rec->op == OP_DUMMY || rec->op == OP_LINE) continue;
    if (rec->op == OP_LABEL) { load = (psd *)0; continue; }
    if (rec->op == OP_MOVI && rec->ea2->base == 0) {
      if (load && operands_equal(rec->ea1, load->ea1) && !is_record_volatile(rec) && !is_movi_feeding_stack_add(node, rec) && rec->ea1->labels == (label_ref *)0) delete_psd_record(rec);
      else load = rec;
    }
    else if (rec->op == OP_CALL || rec->op == OP_JSR || rec->op == OP_BSR || rec->op == OP_BSRF || rec->op == OP_TRAPA || record_changes_register(rec, 0)) load = (psd *)0;
  }
}
// entry: '''),
    ('shcpep','find_block_with_common_tail','             (g_common_tail_count =\n                   count_common_tail_records\n                             (g_current_block','             (old_clean_r0(pcVar1), g_common_tail_count =\n                   count_common_tail_records\n                             (g_current_block'),
    ('shcpep','find_block_with_common_tail','              g_common_tail_count =\n                   count_common_tail_records(cur_block,pcVar1','              old_clean_r0(pcVar1);\n              g_common_tail_count =\n                   count_common_tail_records(cur_block,pcVar1'),
    ('shcpep','find_block_with_common_tail','         (g_common_tail_count =\n               count_common_tail_records(pcVar1,cur_block','         (old_clean_r0(pcVar1), g_common_tail_count =\n               count_common_tail_records(pcVar1,cur_block'),
    # PEP_OLD_POOL 4096: the constants are written without a jump at 464 where there is a 16-bit one, not at 462
    ('shcpep','decide_literal_pool_placement','    else if (PEPK(FORCE_W, 0x1ce) < ','    else if ((old_setting("PEP_OLD_POOL") & 4096 ? 0x1d0 : PEPK(FORCE_W, 0x1ce)) < '),
    # GEN_OLD_SWITCH & 32: a switch over a known number, as in an inlined routine, goes straight to its case and compares nothing
    ('shcgen','generate_switch_statement','  generate_statement_expression(selector,0,0);\n','''  old_known = old_setting("GEN_OLD_SWITCH") & 32 && selector->op == IL_CONST; old_value = selector->val;
  if (!old_known) generate_statement_expression(selector,0,0);
'''),
    ('shcgen','generate_switch_statement','  bool use_compare_chain;\n','  bool use_compare_chain;\n  int old_known, old_value; short old_to = 0;\n'),
    ('shcgen','generate_switch_statement','  if (use_compare_chain) {\n    uVar2 = emit_switch_compare_chain(serial,filno,uVar2);\n  }\n','''  if (old_known) {
    int *rec = (int *)g_switch_cases, k; short to = g_switch_default_label;
    for (k = 0; k < g_switch_case_count; k++) if (rec[2 * k] == old_value) to = *(short *)(rec + 2 * k + 1);
    old_to = to; uVar2 = 0;
  }
  else if (use_compare_chain) {
    uVar2 = emit_switch_compare_chain(serial,filno,uVar2);
  }
'''),
    ('shcgen','generate_switch_statement','// entry: ','int old_switch_known, old_switch_dead, old_switch_to; void *old_switch_node;\n// entry: '),
    ('shcgen','generate_switch_statement','  generate_statement(pgVar3);\n','  { int known = old_switch_known, dead = old_switch_dead, to = old_switch_to; void *node = old_switch_node;\n    old_switch_known = old_known; old_switch_node = sw; if (old_known) { old_switch_dead = 1; old_switch_to = dead ? -1 : old_to; }\n    generate_statement(pgVar3); old_switch_known = known; old_switch_dead = dead; old_switch_to = to; old_switch_node = node; }\n'),
    ('shcgen','gen_label_statement','// entry: ','extern int old_switch_known, old_switch_dead, old_switch_to;\n// entry: '),
    ('shcgen','gen_label_statement','  fill_label_record((psd *)&g_psd_scratch,op,labno','  if (old_switch_known && (op == OP_CLABEL || op == OP_DLABEL)) { op = OP_LABEL; if (labno == old_switch_to) old_switch_dead = 0; }\n  fill_label_record((psd *)&g_psd_scratch,op,labno'),
    ('shcgen','generate_switch_statement','  fill_psd_record((psd *)&g_psd_scratch,OP_SWBGN,\'\\x02\',\'\\0\',g_stmt_serial,g_msg_filn,g_msg_line,\n                  (ea *)0x0,(ea *)0x0,0,\'\\0\');\n  emit_psd_record((psd *)&g_psd_scratch,0);\n','  fill_psd_record((psd *)&g_psd_scratch,OP_SWBGN,\'\\x02\',\'\\0\',g_stmt_serial,g_msg_filn,g_msg_line,\n                  (ea *)0x0,(ea *)0x0,0,\'\\0\');\n  if (!old_known) emit_psd_record((psd *)&g_psd_scratch,0);\n'),
    ('shcgen','generate_switch_statement','  fill_psd_record((psd *)&g_psd_scratch,OP_SWEND,\'\\x02\',\'\\0\',g_stmt_serial,g_msg_filn,g_msg_line,\n                  (ea *)0x0,(ea *)0x0,0,\'\\0\');\n  emit_psd_record((psd *)&g_psd_scratch,0);\n','  fill_psd_record((psd *)&g_psd_scratch,OP_SWEND,\'\\x02\',\'\\0\',g_stmt_serial,g_msg_filn,g_msg_line,\n                  (ea *)0x0,(ea *)0x0,0,\'\\0\');\n  if (!old_known) emit_psd_record((psd *)&g_psd_scratch,0);\n'),
    ('shcgen','emit_psd_record','// entry: ','extern int old_switch_dead;\n// entry: '),
    ('shcgen','emit_psd_record','  if (OR_INDEX_HOLD(rec, pool_size))\n','  if (old_switch_dead) return;\n  if (OR_INDEX_HOLD(rec, pool_size))\n'),
    ('shcgen','generate_statement','// entry: ','extern int old_switch_known, old_switch_dead; extern void *old_switch_node;\n// entry: '),
    ('shcgen','generate_statement','    gen_break_statement();\n','    if (old_switch_known && (stmt->parent == old_switch_node || (stmt->parent->op == IL_BLOCK || stmt->parent->op == IL_CLABEL || stmt->parent->op == IL_DLABEL) && (stmt->parent->parent == old_switch_node || stmt->parent->parent->op == IL_BLOCK && stmt->parent->parent->parent == old_switch_node))) old_switch_dead = 1;\n    gen_break_statement();\n'),
    # GEN_OLD_SWITCH=1: the comparisons of a switch stand behind its cases, with a jump to them in front
    # 4: that jump goes through r3 if it is long, so r1 is free for a variable that is dead there; 8: the one to a jump table's dispatch too
    # 16: and r3 counts as the register chosen last then
    ('shcgen','generate_switch_statement','  bool use_compare_chain;\n','  bool use_compare_chain;\n  short old_label = 0, old_count = 0, old_default = 0;\n  ushort old_line = 0;\n  void *old_cases = 0;\n  int old_table = 0, old_min = 0, old_max = 0;\n'),
    ('shcgen','generate_switch_statement','  else if (use_compare_chain) {\n    uVar2 = emit_switch_compare_chain(serial,filno,uVar2);\n  }\n','  else if (use_compare_chain && old_setting("GEN_OLD_SWITCH") & 1) {\n    int *rec = (int *)g_switch_cases; int n;\n    old_line = uVar2; old_cases = g_switch_cases; old_count = g_switch_case_count; old_default = g_switch_default_label;\n    old_label = make_new_label_number(); uVar2 = 1;\n    for (n = 0; n < old_count; n++) if (rec[2 * n] < -0x80 || rec[2 * n] > 0x7f) uVar2 = 3;\n    fill_psd_record((psd *)&g_psd_scratch,OP_JUMP,\'\\x02\',\'\\0\',serial,filno,old_line,make_label_operand(old_label),(ea *)0x0,0,(char)(old_setting("GEN_OLD_SWITCH") & 4 ? 3 : CHAIN_SCRATCH_REG()));\n    emit_psd_record((psd *)&g_psd_scratch,0);\n    uVar2 = uVar2 | (old_setting("GEN_OLD_SWITCH") & 4 ? 8 : CHAIN_JUMP_REGS(2)); g_switch_cases = 0;\n    if (old_setting("GEN_OLD_JUMPREG") & 16384) g_last_chosen_reg = 3;\n  }\n  else if (use_compare_chain) {\n    uVar2 = emit_switch_compare_chain(serial,filno,uVar2);\n  }\n'),
    # 2: so does the jump through a table
    ('shcgen','generate_switch_statement','  else {\n    uVar2 = emit_switch_jump_table(serial,sw);\n  }\n','''  else if (old_setting("GEN_OLD_SWITCH") & 2) {
    old_table = 1; old_min = g_switch_min_case; old_max = g_switch_max_case;
    old_line = uVar2; old_cases = g_switch_cases; old_count = g_switch_case_count; old_default = g_switch_default_label;
    old_label = make_new_label_number(); uVar2 = 3;
    fill_psd_record((psd *)&g_psd_scratch,OP_JUMP,'\\x02','\\0',serial,filno,old_line,make_label_operand(old_label),(ea *)0x0,0,(char)(old_setting("GEN_OLD_SWITCH") & 8 ? 3 : CHAIN_SCRATCH_REG()));
    emit_psd_record((psd *)&g_psd_scratch,0);
    if (old_setting("GEN_OLD_SWITCH") & 16) g_last_chosen_reg = 3;
    g_switch_cases = 0;
  }
  else {
    uVar2 = emit_switch_jump_table(serial,sw);
  }
'''),
    ('shcgen','generate_switch_statement','  if (g_break_label != 0) {\n    fill_label_record(',"  if (old_label != 0) {\n    fill_psd_record((psd *)&g_psd_scratch,OP_JUMP,'\\x02','\\0',serial,filno,old_line,make_label_operand(g_break_label),(ea *)0x0,0,(char)CHAIN_SCRATCH_REG());\n    emit_psd_record((psd *)&g_psd_scratch,0);\n    fill_label_record((psd *)&g_psd_scratch,OP_LABEL,old_label,(short)g_sptravel);\n    emit_psd_record((psd *)&g_psd_scratch,0);\n    g_switch_cases = old_cases; g_switch_case_count = old_count; g_switch_default_label = old_default;\n    if (old_table) { g_switch_min_case = old_min; g_switch_max_case = old_max; invalidate_register_contents(emit_switch_jump_table(serial,sw)); }\n    else invalidate_register_contents(emit_switch_compare_chain(serial,filno,old_line));\n    if (old_setting(\"GEN_OLD_JUMPREG\") & 32768) g_last_chosen_reg = 3;\n    if (g_switch_cases != 0) stock_free(g_switch_cases);\n    g_switch_cases = 0;\n  }\n  if (g_break_label != 0) {\n    fill_label_record("),
    # GEN_OLD_DIV=1: only a division by 2 is done with shifts; those by 4, 8 and so on call _divls like any other
    ('shcgen','select_node_template','      column = select_matrix_column(operand,rules,*(char *)((int)matrix + right_class * 2 + 0x15));\n','''      int old_val = 0;
      if (old_setting("GEN_OLD_DIV") && (node->op == IL_DIV || node->op == IL_A_DIV) && operand && operand->op == IL_CONST && (node->type & 4) == 0 && operand->val > 2 && !(operand->val & operand->val - 1)) {
        old_val = operand->val; operand->val = 3;
      }
      column = select_matrix_column(operand,rules,*(char *)((int)matrix + right_class * 2 + 0x15));
      if (old_val) operand->val = old_val;
'''),
    # MDL_CONST_LOG=file (in the environment): a line for each constant that could be kept in a register: routine, constant, weight, its uses as
    # block:number (L: in a loop), the block that all are reached through
    ('shcmdl','choose_const_dominator',"  if (CONST_AT_ENTRY()) {\n","""  { char *lf = getenv("MDL_CONST_LOG"); extern FILE *fopen(const char*,const char*); 
    if (lf) { FILE *f = fopen(lf,"a"); int *u = *(int **)((int)reg->chain + 8); bblock *d = (bblock *)u[1]; int *q; il_node *n = (il_node *)u[2];
      fprintf(f,"%s ",(*(symbol **)(g_sd + 0x26efc))[(*(il_node **)(g_sd + 0x1e738))->symx].name);
      if (*(short *)reg->chain == 4 || *(short *)reg->chain == 1) { int sx; if (n->op != IL_ID) n = n->child; sx = n->symx; fprintf(f,"%s ",sx > 0 ? (*(symbol **)(g_sd + 0x26efc))[sx].name : "?"); }
      else fprintf(f,"#%08x ",*(unsigned *)((int)reg->chain + 4));
      fprintf(f,"%d ",reg->priori);
      for (q = u; q; q = (int *)*q) { int k = 0; il_node *r; bblock *b = (bblock *)q[1]; for (r = (il_node *)q[2]; r; r = r->refchn) k++; if (d) d = find_common_dominator(d,b); fprintf(f,"%d:%d%s,",b->number,k,b->lptbl ? "L" : ""); }
      fprintf(f," %d%s\\n",d ? d->number : -1,d && d->lptbl ? "L" : ""); fclose(f); } }
  if (CONST_AT_ENTRY()) {\n"""),
    # ASM_OLD_ISSUE 2048: the scheduler takes a conditional branch for four bytes; 4096: any branch for two
    ("shcasm", "commit_scheduled_pipeline_entry",
     """((op_code == OP_JSR || (op_code == OP_RTS)))) || (op_code == OP_BT_S)) ||""",
     """((op_code == OP_JSR || (op_code == OP_RTS)))) || (op_code == OP_BT_S)) ||
      (old_setting("ASM_OLD_ISSUE") & 2048 && (op_code == OP_BT || op_code == OP_BF)) ||"""),
    ("shcasm", "commit_scheduled_pipeline_entry",
     """    g_pipeline_code_offset = g_pipeline_code_offset + '\\x04';""",
     """    g_pipeline_code_offset = g_pipeline_code_offset + (old_setting("ASM_OLD_ISSUE") & 4096 ? 2 : 4);"""),
    # 16777216: `movt rN / add #-1,rN / neg rN,rN`, the opposite of the T bit, counts as two instructions
    ("shcasm", "commit_scheduled_pipeline_entry",
     """  g_pipeline_window[index].next = -2;
""",
     """  g_pipeline_window[index].next = -2;
  if (old_setting("ASM_OLD_ISSUE") & 16777216) {
    static int seen;
    psd *r = &g_pipeline_window[index].rec;
    if (r->op == OP_MOVT) seen = 1;
    else if (seen == 1 && r->op == OP_ADD && r->ea1 && (r->ea1->type & 0x1f) == 7 && r->ea1->disp == -1) seen = 2;
    else { if (seen == 2 && r->op == OP_NEG) g_pipeline_code_offset -= 2; seen = 0; }
  }
"""),
    # PHASE_LOG=file: and every choice it makes: the entry in the window, its operation, the address, the number of entries
    ("shcasm", "commit_scheduled_pipeline_entry",
     """  g_pipeline_window[index].next = -2;
""",
     """  g_pipeline_window[index].next = -2;
  if (getenv("PHASE_LOG")) {
    FILE *f = fopen(getenv("PHASE_LOG"), "a");
    if (f) { fprintf(f, "  %d op %x at %x of %d\\n", index, g_pipeline_window[index].rec.op, g_pipeline_code_offset & 0xff, (int)(short)g_pipeline_window_last_index + 1); fclose(f); }
  }
"""),
    # PHASE_LOG=file: every address the scheduler gives a label, next to what it had counted
    ("shcasm", "commit_scheduled_pipeline_entry",
     """    g_pipeline_code_offset = (char)label_sym->value;""",
     """    if (getenv("PHASE_LOG")) {
      FILE *f = fopen(getenv("PHASE_LOG"), "a");
      if (f) { fprintf(f, "%s %d value %x counted %x\\n", (label_sym->kind & 0x1f) == 1 ? label_sym->name : "-", label_sym->number, (int)label_sym->value, g_pipeline_code_offset & 0xff); fclose(f); }
    }
    g_pipeline_code_offset = (char)label_sym->value;"""),
    # ASM_OLD_WINDOW=n: the scheduler sees at most n instructions at once, for 32
    ("shcasm", "load_pipeline_window", """  n_entries = 0;
  last_entry = (pipeline_entry *)0x0;""", """  int window = old_setting("ASM_OLD_WINDOW");
  if (window <= 0 || window > 0x20) window = 0x20;
  n_entries = 0;
  last_entry = (pipeline_entry *)0x0;"""),
    ("shcasm", "load_pipeline_window", """         (n_entries < 0x20))) {""", """         (n_entries < window))) {"""),
    ("shcasm", "load_pipeline_window", """(OP_FLABEL < cur_rec.op)) && (n_entries < 0x20)""", """(OP_FLABEL < cur_rec.op)) && (n_entries < window)"""),
    ("shcasm", "load_pipeline_window", """(0x1f < n_entries)""", """(window - 1 < n_entries)"""),
    ("shcasm", "load_pipeline_window", """if ((n_entries < 0x20) && (cur_rec.op == OP_C_JMP))""", """if ((n_entries < window) && (cur_rec.op == OP_C_JMP))"""),
    # MDL_OLD_ENDLESS=1: for(;;) and while(1) become do while(1), so that nothing jumps to a test that isn't there
    ("shcmdl", "convert_for_loops_to_do",
     """    if (((lp->repet != 0) || ((lp->flag & 0x8000) != 0)) && ((lp->flag & 0x1000) == 0)) {""",
     """    if (old_setting("MDL_OLD_ENDLESS") & 1 && (lp->node->op == IL_FOR || lp->node->op == IL_WHILE)) {
      il_node *test = lp->node->child->next;
      if (lp->node->op == IL_FOR) test = test->next->next;
      if (test && (test->op == IL_NULL || test->op == IL_CONST && test->val != 0)) {
        if (lp->node->op == IL_FOR) {
          delete_operand(lp->node,3);
          delete_operand(lp->node,1);
          test = lp->node->child->next;
        }
        if (test->op == IL_NULL) { test->op = IL_CONST; test->type = '\\x10'; test->val = 1; test->nodes = '\\x01'; }
        lp->node->op = IL_DO;
        lp->flag = lp->flag | 0x400;
        return;
      }
    }
    if (((lp->repet != 0) || ((lp->flag & 0x8000) != 0)) && ((lp->flag & 0x1000) == 0)) {"""),
    # MDL_OLD_DOWN 256: `i > -1` counts as `i >= 0`, no jump to the test; where the test became `p > table - 12` the jump stays
    ('shcmdl','convert_for_loops_to_do','((lp->flag & 0x1000) == 0)) {','((lp->flag & 0x1000) == 0) && !(old_setting("MDL_OLD_DOWN") & 4 && lp->repet == 0 && lp->node->flag2 & 0x2000 && lp->node->op != IL_DO) && !(lp->node->flag2 & 0x1000 && lp->repet > 1 && lp->node->op == IL_FOR && lp->node->child->next->next->next->op != IL_GE && !(old_setting("MDL_OLD_DOWN") & 256 && lp->node->child->next->next->next->op == IL_GT && lp->node->child->next->next->next->child->next->op == IL_CONST && lp->node->child->next->next->next->child->next->val == -1)) && !(old_setting("MDL_OLD_DOWN") & 256 && lp->node->op == IL_FOR && lp->node->child->next->next->next->op == IL_GT && (lp->node->child->next->next->next->child->type & 0xe0) == 0x40)) {'),
    # GEN_OLD_MUL=1: x * (2^l + 2^h) is (x << l) + (x << h), not (x + (x << (h - l))) << l
    ("shcgen", "expand_multiply_by_constant",
     """  cost = 1;
  run_length = count_leading_bits_equal(multiplier,0x20,0);""",
     """  if (old_setting("GEN_OLD_MUL") && emit && !negative && !(multiplier & 1)) {
    uint low = multiplier & -multiplier, high = multiplier ^ low;
    int l = 0, h = 0;
    if (high && !(high & high - 1)) {
      while (low >> l != 1) l++;
      while (high >> h != 1) h++;
      emit_shift_by_constant(dest, '\\x02', l);
      emit_shift_by_constant(*source, '\\x02', h);
      dst_copy = copy_ea(dest);
      src_copy = copy_ea(*source);
      emit_psd_for_node(0x60, -1, '\\0', '\\x02', src_copy, dst_copy, (gen_node *)0x0);
      return 1;
    }
  }
  cost = 1;
  run_length = count_leading_bits_equal(multiplier,0x20,0);"""),
    # GEN_OLD_HELD: a number to be stored that r0 happens to hold, as the offset in @(r0,rN), isn't stored from r0
    ('shcgen','prepare_constant_node','  position = operand_position(node);\n','  position = operand_position(node);\n  if (reg == 0 && old_setting("GEN_OLD_HELD") & 1 && parent->op == IL_ASSIGN && position == 2 && (node->type & 0xe0) == 0 && (node->type & 0x18) >= 0x10) { g_content_hit = iVar2; return; }\n'),
    # GEN_OLD_MEMBER=1: p->m |= 1 with m far away: r0 isn't the index when the operation wants it for itself
    ("shcgen", "prepare_member_node",
     """       (((parent_op != IL_ASSIGN && ((""",
     """       (((parent_op != IL_ASSIGN && !(old_setting("GEN_OLD_MEMBER") && (parent_op == IL_A_OR || parent_op == IL_A_XOR || parent_op == IL_A_AND) &&
         node->next && node->next->op == IL_CONST && node->next->val >= 0 && node->next->val < 256) && (("""),
    # GEN_OLD_CHAIN: f((v = p->m)->a, v) with v in memory: the value isn't computed in the register where it's wanted
    # but in a scratch one, stored, and copied. 1: decided after the right side, 2: before it; 4: also in v = p->m = value;
    # 8: f(v = p->m, v) too: it is loaded into a scratch register, stored, and copied to that of the argument
    ("shcgen", "generate_assign_node",
     """  saved_var_gpr_mask = g_var_gpr_mask;
  left_reg_handed_over = false;""",
     """#define OLD_CHAIN(when) if (old_setting("GEN_OLD_CHAIN") & when && node->parent && ((left->desc->value).type & 0x1f) != 1 && \\
      (old_setting("GEN_OLD_CHAIN") & 4 || node->parent->op != IL_ASSIGN) && node->desc->pref_regs != 1) \\
    { if (right->desc->pref_regs == node->desc->pref_regs && when == 2) right->desc->pref_regs = 0; node->desc->pref_regs = 0; }
  OLD_CHAIN(2)
  saved_var_gpr_mask = g_var_gpr_mask;
  left_reg_handed_over = false;"""),
    ("shcgen", "generate_assign_node",
     """  g_var_gpr_mask = saved_var_gpr_mask;
""",
     """  g_var_gpr_mask = saved_var_gpr_mask;
  OLD_CHAIN(1)
  old_target = 0;
  if (old_setting("GEN_OLD_CHAIN") & 8 && node->desc->target_regs && ((left->desc->value).type & 0x1f) != 1) {
    old_target = node->desc->target_regs; node->desc->target_regs = 0; node->desc->pref_regs = 0;
  }
"""),
    ("shcgen", "generate_assign_node", "  if (left->op == IL_ID) {\n    forget_register_copies_of_variable(left);\n", "  if (old_target) node->desc->target_regs = old_target;\n  if (left->op == IL_ID) {\n    forget_register_copies_of_variable(left);\n"),
    ("shcgen", "generate_assign_node", "  bool left_reg_handed_over;\n", "  bool left_reg_handed_over;\n  ushort old_target = 0;\n"),
    # PEP_OLD_THREAD: a branch to a block that only jumps on isn't sent on when that jump 1: leaves a loop, 2: goes back to its top,
    # 4: is a break written at the end of a switch; 8: nor is the jump over an else in front of it, by the pass that compares a block with
    # what leads to it
    ("shcpep", "simplify_flow_block",
     """!pep_no_thread_here((int *)block, (int *)pfVar1) &&""",
     """!pep_no_thread_here((int *)block, (int *)pfVar1) && !jump_crosses_loop(block, pfVar1) && !goes_to_kept(block) &&"""),
    ("shcpep", "simplify_flow_block",
     """char __cdecl simplify_flow_block(flow_block *block)""",
     """extern short old_kept[64]; extern int old_kept_count;
int goes_to_kept(flow_block *from)
{
  int i;
  psd *p;
  if (!from->code || !(p = find_next_psd_record(from->code, from->code->psd)) || p->op != OP_JUMP) return 0;
  if (from->code) for (i = 0; i < old_kept_count && i < 64; i++) if (old_kept[i] == from->code->labno && !(from->flags & 0x10)) return 1;
  return 0;
}
static int comes_before(flow_block *a, flow_block *b) { for (; a; a = a->next) if (a == b) return 1; return 0; }
static int jump_crosses_loop(flow_block *from, flow_block *to)
{
  int rule = old_setting("PEP_OLD_THREAD"); flow_block *b;
  if (!rule) return 0;
  if (comes_before(to, from)) return rule & 2;
  b = to->prev;    /* what follows a loop follows its jump back */
  if (!(rule & 1) || !b || !b->target || !comes_before(b->target, from)) return 0;
  if (rule & 4 && b->target->prev && !(b->target->prev->flags & 1)) { psd *own = find_block_final_record(from->code), *test = find_block_final_record(to->prev->code); if (own && test && own->expno != test->expno) return 1; }
  while (b->prev && b->code && !b->code->labno) b = b->prev;
  return !b->prev || !(b->prev->flags & 1);    /* a switch's comparisons jump back too, but no case runs into them */
}
int old_kept_break(flow_block *from)
{
  psd *p;
  if (!(old_setting("PEP_OLD_THREAD") & 8) || !from->code || !from->target || !from->code->psd || !(p = find_next_psd_record(from->code, from->code->psd)) || p->op != OP_JUMP) return 0;
  return jump_crosses_loop(from, from->target) != 0;
}
char __cdecl simplify_flow_block(flow_block *block)"""),
    # PEP_OLD_JUMP 256: the last bt of a switch's comparisons is dropped where its case only jumps to what follows
    ("shcpep", "delete_branch_to_next_label", "int __cdecl delete_branch_to_next_label(psd *label_rec)", """int old_last_branches;
static int only_jumps_to(code_node *branch, short from, short to) {
  code_node *b; psd *p;
  for (b = g_current_node_list; b && b->labno != from; b = b->next_block) if (b == branch) return 0;    /* a switch's comparisons jump back */
  while (b && !block_has_code_records(b)) b = b->next_block;
  if (!b) return 0;
  for (p = b->psd; p && (p->op == OP_LABEL || p->op == OP_CLABEL || p->op == OP_DLABEL || p->op == OP_LINE); p = find_next_psd_record(b, p));
  return p && p->op == OP_JUMP && p->ea1 && p->ea1->labels && p->ea1->labels->labno1 == to;
}
/* nothing leads to that case any more: it goes too */
static void drop_empty_case(short number) {
  code_node *b, *c, *before = 0; symbol *y; psd *p;
  for (y = g_symbol_hash[number % 0x3fd]; y && y->number != number; y = y->hash_next);
  for (b = g_current_node_list; b && b->labno != number; b = b->next_block) if (block_has_code_records(b)) before = b;
  if (!y || y->ref_count || !b || !before || !block_has_code_records(b)) return;
  for (c = before->next_block; c != b; c = c->next_block) if (c->labno) {      /* another case that is just as empty */
    for (y = g_symbol_hash[c->labno % 0x3fd]; y && y->number != c->labno; y = y->hash_next);
    if (y && y->ref_count) return;
  }
  p = find_block_final_record(before);
  if (!p || p->op != OP_JUMP && p->op != OP_RETURN) return;
  p = find_block_final_record(b);
  release_label_refs_of_record(p, 2);
  delete_psd_record(p);
  b->target_labno = 0;
}
/* 2048: where several cases have nothing but the same jump, their comparisons go where it goes, and a last one followed by that jump is dropped */
static psd *old_lone_jump(code_node *b) {
  psd *j, *q;
  if (!block_has_code_records(b) || !(j = find_block_final_record(b)) || j->op != OP_JUMP || !j->ea1 || !j->ea1->labels) return 0;
  for (q = b->psd; q && (q->op == OP_DUMMY || q->op == OP_LINE || q->op == OP_CLABEL || q->op == OP_SWBGN || q->op == OP_SWEND); q = find_next_psd_record(b, q));
  return q == j ? j : 0;
}
/* 16384: a case of which the merging of equal ends left nothing but the jump: its comparison goes where that goes, the default's jump doesn't */
void old_emptied_cases(void) {
  extern short old_kept[64]; extern int old_kept_count;
  code_node *b, *n, *c, *last; psd *p, *j; short to;
  for (n = g_current_node_list; n; n = n->next_block) {
    if (!n->labno || !(j = old_lone_jump(n)) || !pep_xj_label_was_made(to = j->ea1->labels->labno1)) continue;
    for (last = 0, b = n->next_block; b; b = b->next_block) {
      if (!block_has_code_records(b) || !(p = find_block_final_record(b)) || p->op != OP_JUMPT || !p->ea1 || !p->ea1->labels || p->ea1->labels->labno1 != n->labno) continue;
      release_label_refs_of_record(p, 2); p->ea1->labels->labno1 = to; b->target_labno = to; increment_label_ref_count(to); last = b;
    }
    if (!last) continue;
    old_kept[old_kept_count++ & 63] = n->labno;
    for (c = g_current_node_list, b = 0; c != n; c = c->next_block) if (block_has_code_records(c)) b = 0; else if (!b) b = c;
    for (; b && b != n; b = b->next_block) if (b->labno) old_kept[old_kept_count++ & 63] = b->labno;
  }
}
void old_idle_cases(void) {
  code_node *b, *n, *c; psd *p, *j; short to; int k;
  for (c = g_current_node_list; c; c = c->next_block) {
    if (!c->labno || !(j = old_lone_jump(c))) continue;
    to = j->ea1->labels->labno1;
    for (k = 0, n = g_current_node_list; n; n = n->next_block) if (n->labno && (j = old_lone_jump(n)) && j->ea1->labels->labno1 == to) k++;
    if (k < 2) {    /* one is enough where it is compared with, not where a table leads to it */
      if (!(old_setting("PEP_OLD_JUMP") & 32768)) continue;
      for (b = c; b; b = b->next_block) if (block_has_code_records(b) && (p = find_block_final_record(b)) && p->op == OP_JUMPT && p->ea1 && p->ea1->labels && p->ea1->labels->labno1 == c->labno) break;
      if (!b) {    /* or where the merging of ends emptied it, and its comparisons were sent on (16384) */
        extern short old_kept[64]; extern int old_kept_count;
        for (k = 0; k < old_kept_count && k < 64 && old_kept[k] != c->labno; k++);
        if (k >= old_kept_count || k >= 64) continue;
      }
    }
    for (n = g_current_node_list; n; n = n->next_block) {
      if (!n->labno || n->labno == to || !(j = old_lone_jump(n)) || j->ea1->labels->labno1 != to) continue;
      for (b = n; b; b = b->next_block) {
        if (!block_has_code_records(b) || !(p = find_block_final_record(b)) || p->op != OP_JUMPT || !p->ea1 || !p->ea1->labels || p->ea1->labels->labno1 != n->labno) continue;
        release_label_refs_of_record(p, 2); p->ea1->labels->labno1 = to; b->target_labno = to; increment_label_ref_count(to);
      }
      drop_empty_case(n->labno);
    }
    for (b = c; b; b = b->next_block) {
      if (!block_has_code_records(b) || !(p = find_block_final_record(b)) || p->op != OP_JUMPT || !p->ea1 || !p->ea1->labels || p->ea1->labels->labno1 != to) continue;
      for (n = b->next_block; n && !block_has_code_records(n) && !n->labno; n = n->next_block);
      if (!n || n->labno || !(j = old_lone_jump(n)) || j->ea1->labels->labno1 != to) continue;
      release_label_refs_of_record(p, 2); delete_psd_record(p); b->target_labno = 0;
    }
  }
}
int __cdecl delete_branch_to_next_label(psd *label_rec)"""),
    ("shcpep", "delete_branch_to_next_label", "      if (*(short *)&label_rec->ea1 == dest_labno && !(op == OP_JUMP &&",
     "      if ((old_last_branches ? (op == OP_JUMPT || op == OP_JUMPF) && only_jumps_to(prev_block, dest_labno, *(short *)&label_rec->ea1) : *(short *)&label_rec->ea1 == dest_labno) && !(op == OP_JUMP &&"),
    ("shcpep", "delete_branch_to_next_label", "    if (prev_block != (code_node *)0x0) {\n      delete_trailing", "    if (prev_block != (code_node *)0x0 && !old_last_branches) {\n      delete_trailing"),
    ("shcpep", "delete_branch_to_next_label", "        release_label_refs_of_record(rec,release_mode);", "        release_label_refs_of_record(rec,release_mode);\n        if (old_last_branches) drop_empty_case(dest_labno);"),
    # PEP_OLD_JUMP 128: but the jump to an empty default behind a switch's comparisons isn't kept
    ("shcpep", "simplify_flow_block",
     """keep_jump_to_next((int *)block) ||""",
     """(keep_jump_to_next((int *)block) && !(old_setting("PEP_OLD_JUMP") & 128 && ends_comparisons(pfVar1))) ||"""),
    ("shcpep", "simplify_flow_block",
     """static int jump_crosses_loop(""",
     """static int ends_comparisons(flow_block *jump)
{
  flow_block *before = jump->prev; psd *rec;
  if (!before || !before->code || !before->target || !jump->code || jump->code->labno) return 0;
  /* a default whose end was merged with another's wasn't empty */
  if (old_setting("PEP_OLD_JUMP") & 1024 && jump->target && jump->target->code && pep_xj_label_was_made(jump->target->code->labno)) return 0;
  rec = find_block_final_record(before->code);
  return rec && rec->op == OP_JUMPT && comes_before(before->target, before);
}
static int jump_crosses_loop("""),
    # GEN_OLD_PICK 16384: the address of a global that is added to r0, @(r0,rN), goes to the next register down from the last one; a number still to r1
    ("shcgen", "choose_move_entry_register",
     """              ((cVar1 == '\\0' || ((dst->base == cVar1 || (((excluded | uVar2) & 1) == 0)))))))) {
            g_last_chosen_reg = -1;
            reg = choose_general_register(avoid_mask,1,'\\x01');
""",
     """              ((cVar1 == '\\0' || ((dst->base == cVar1 || (((excluded | uVar2) & 1) == 0)))))))) {
            if (old_setting("GEN_OLD_PICK") & 16384 && avoid_mask & 1 && src->labels) reg = choose_general_register(avoid_mask,0,'\\0');
            else { g_last_chosen_reg = -1;
            reg = choose_general_register(avoid_mask,1,'\\x01'); }
"""),
    # GEN_OLD_LAST, what is still remembered of the last register chosen: 16: when r0 was wanted for a move, 128: when nothing
    # special was; 32: when a node's registers are given back; 64: r0 is never the last register
    ("shcgen", "choose_move_entry_register",
     """ushort __cdecl
choose_move_entry_register
""",
     """static short choose_and_remember(ushort avoid, int wanted, char up, char last)
{
  short reg = choose_general_register(avoid, wanted, up);
  if (wanted == 1 ? old_setting("GEN_OLD_LAST") & 16 : wanted == 0 ? old_setting("GEN_OLD_LAST") & 128 : 0) g_last_chosen_reg = last;
  return reg;
}
#define choose_general_register(avoid, wanted, up) choose_and_remember(avoid, wanted, up, old_last)
ushort __cdecl
choose_move_entry_register
"""),
    ("shcgen", "choose_move_entry_register",
     """  ushort avoid_mask;
""",
     """  ushort avoid_mask;
  char old_last = g_last_chosen_reg;
"""),
    ("shcgen", "release_node_registers",
     """  if (!RELEASE_KEEPS_LAST()) {""",
     """  if (!RELEASE_KEEPS_LAST() && !(old_setting("GEN_OLD_LAST") & 32)) {"""),
    ("shcgen", "choose_general_register",
     """  g_last_chosen_reg = chosen;
""",
     """  if (chosen || !(old_setting("GEN_OLD_LAST") & 64)) g_last_chosen_reg = chosen;
"""),
    # GEN_OLD_RANK 16: the last register chosen comes behind the others among the wanted ones too; 32: only if more than one is wanted
    ("shcgen", "rank_register_choice",
     """      return 1;
    }
    return 0;""",
     """      return 1;
    }
    if ((old_setting("GEN_OLD_RANK") & 16 || old_setting("GEN_OLD_RANK") & 32 && (preferred & preferred - 1)) && contents != g_fpr_contents && g_last_chosen_reg == reg) return 1;
    return 0;"""),
    # GEN_OLD_RANK 128: 1 doesn't go for a register that holds what was just saved on the stack
    # GEN_OLD_RANK 64: a wanted register that holds a known value is as good as an empty one
    ("shcgen", "rank_register_choice",
     """    if ((reg < 4) && (((contents""",
     """    if ((reg < 4) && !(old_setting("GEN_OLD_RANK") & 64) && (((contents"""),
    # GEN_OLD_TABLE: a scratch register that a table's address was added from isn't chosen again before the call, if another will do;
    # 1: for the address of the routine to call; 2: for anything else, as long as r2 will do
    ('shcgen','rank_register_choice','// entry: ','int old_tables, old_callee;\n// entry: '),
    ('shcgen','rank_register_choice',"  if ((reg == 1) && (old_setting(\"GEN_OLD_RANK\") & 2)) {\n","  if (contents != g_fpr_contents && (bit & old_tables) && (old_setting(\"GEN_OLD_TABLE\") & (old_callee ? 1 : 2)) && (old_callee || !(old_avoid & 4))) return 5;\n  if ((reg == 1) && (old_setting(\"GEN_OLD_RANK\") & 2)) {\n"),
    ('shcgen','choose_call_registers','// entry: ','extern int old_callee;\n// entry: '),
    ('shcgen','choose_call_registers',"g_last_chosen_reg = -1;\n    reg = choose_general_register(1,0,'\\0');","g_last_chosen_reg = -1;\n    old_callee = 1; reg = choose_general_register(1,0,'\\0'); old_callee = 0;"),
    ('shcgen','generate_statement_expression','// entry: ','extern int old_tables;\n// entry: '),
    # GEN_OLD_POST: 1: `v = x++` on a variable whose address has no register is v = (x = x + 1) - 1, and the address is loaded again for the store;
    # 2: so is `x |= 1` (&=, ^=) on a global, when a number stands on the right
    ('shcgen','generate_statement_expression','// entry: ',"""static gen_node *old_node(il_op op, gen_node *like) {
  gen_node *n = alloc_gen_node(op), *next = n->next;
  *n = *like; n->op = op; n->child = n->next = n->parent = 0; n->desc = 0; n->symx = 0; n->lreg = 0; n->val = n->val2 = n->val3 = 0;
  return n;
}
static gen_node *old_place(gen_node *c) {
  gen_node *n, *k, *last = 0;
  if (!(c->op == IL_ID && c->lreg == 0 && c->symx > 0 && !c->child) && !(c->op == IL_QUALIFY && c->child && c->child->op == IL_ID && c->lreg == 0)) return 0;
  n = old_node(c->op, c); n->symx = c->symx; n->val = c->val; n->val2 = c->val2; n->val3 = c->val3;
  if (c->op == IL_ID && g_symbol_table[c->symx + 0xb6].sclass >= 5 && g_symbol_table[c->symx + 0xb6].sclass <= 8) return 0;
  if (c->child) { if ((k = old_place(c->child)) == 0) return 0; prepend_operand(n, k); }
  return n;
}
static void old_post(gen_node *node, int top) {
  gen_node *c;
  for (c = node->child; c; c = c->next) old_post(c, 0);
  c = node->child;
  if (!top && (node->op == IL_POI || node->op == IL_POD) && c && c->op == IL_ID && c->lreg == 0 && c->symx > 0 && !c->child && (node->type & 0xe0) == 0 && (node->type & 0x18) != 0x10) {
    int step = node->op == IL_POI ? 1 : -1;
    gen_node *a = old_node(IL_ASSIGN, node), *sum = old_node(IL_ADD, node), *one = old_node(IL_CONST, node), *back = old_node(IL_CONST, node), *from = old_node(IL_ID, c);
    from->symx = c->symx; from->val = c->val; from->val2 = c->val2; from->val3 = c->val3;
    c->next = 0;
    one->val = step; back->val = -step;
    prepend_operand(sum, one); prepend_operand(sum, from);
    prepend_operand(a, sum); prepend_operand(a, c);
    node->op = IL_ADD; node->val = 0; node->child = 0;
    prepend_operand(node, back); prepend_operand(node, a);
  }
  if (old_setting("GEN_OLD_POST") & 2 && (node->op == IL_A_OR || node->op == IL_A_AND || node->op == IL_A_XOR) && c && c->next && c->next->op == IL_CONST && (node->type & 0xe0) == 0 && (node->type & 0x18) != 0x10) {
    gen_node *by = c->next, *sum, *from;
    from = old_place(c);
    if (!from) return;
    sum = old_node(node->op == IL_A_OR ? IL_B_OR : node->op == IL_A_AND ? IL_B_AND : IL_B_XOR, node);
    c->next = 0;
    prepend_operand(sum, by); prepend_operand(sum, from);
    node->op = IL_ASSIGN; node->child = 0;
    prepend_operand(node, sum); prepend_operand(node, c);
  }
}
// entry: """),
    ('shcgen','generate_statement_expression','  reset_r0_variable_candidates();\n','  if (old_setting("GEN_OLD_POST")) old_post(stmt, 1);\n  reset_r0_variable_candidates();\n'),
    ('shcgen','generate_statement_expression','  saved_gpr_mask = g_used_gpr_mask;','  old_tables = 0;\n  saved_gpr_mask = g_used_gpr_mask;'),
    # GEN_OLD_LAST 1024: after `p->c = 1;` with a char or short and p on the stack, where r0 is chosen for the number first and then the register for p,
    # that register is the last one for a long stored by the next statement through such a pointer
    ('shcgen','generate_statement_expression','// entry: ',"""static int number_last, number_held, number_symx;
static int old_pointer(gen_node *n) {       /* p in `p->c = 1;`, if it's on the stack */
  gen_node *l = n->child;
  if (n->op != IL_ASSIGN || !l->next || l->next->op != IL_CONST || (l->type & 0xe0) || (l->type & 0xf8) > 8) return 0;
  while (l->op == IL_QUALIFY) l = l->child;
  if (l->op != IL_ASTER || l->child->op != IL_ID || l->child->lreg != 0) return 0;
  return l->child->symx;
}
static int old_number(gen_node *n, int size) {
  gen_node *l = n->child; int kind, away = 0;
  if (!(old_setting("GEN_OLD_LAST") & 1024) || n->op != IL_ASSIGN || l->next->op != IL_CONST || (l->type & 0xe0)) return 0;
  kind = l->type & 0xf8;
  if (size == 4 ? kind != 0x10 && kind != 0x18 : kind > 8 || l->op != IL_QUALIFY || l->val2 == 0) return 0;
  for (; l->op == IL_QUALIFY; l = l->child) away += l->val2;
  if (size != 4 && away > (kind ? 30 : 15)) return 0;
  if (l->op != IL_ASTER) return 0;
  l = l->child;
  if (size == 4) while (l->op == IL_ADD || l->op == IL_QUALIFY || l->op == IL_ASTER) l = l->child;
  return l->op == IL_ID && l->lreg == 0 && find_register_holding_variable(l) == -1;
}
// entry: """),
    ('shcgen','generate_statement_expression',"  CTRACE('S', -1, stmt->op);\n  dispatch_and_finalize_code_node(stmt);\n","  CTRACE('S', -1, stmt->op);\n  if (number_last && old_number(stmt, 4)) g_last_chosen_reg = (char)number_last;\n  number_last = 0;\n  saved_number = old_number(stmt, 2);\n  if (saved_number) g_last_chosen_reg = 0;\n  if (saved_number && number_held > 0 && old_pointer(stmt) == number_symx) g_last_chosen_reg = (char)(number_held == 3 ? 0 : number_held + 1);\n  number_held = 0;\n  dispatch_and_finalize_code_node(stmt);\n  if (saved_number && old_setting(\"GEN_OLD_LAST\") & 2048) invalidate_register_contents(0xe);\n  if (saved_number && (stmt->child->desc->value.type & 0x1f) == 8 && stmt->child->desc->value.base > 0 && stmt->child->desc->value.base < 4) number_last = stmt->child->desc->value.base;\n  if (old_setting(\"GEN_OLD_LAST\") & 8192 && stmt->op == IL_ASSIGN && stmt->child->op == IL_ID && stmt->child->lreg == 0 && stmt->child->symx > 0 && (stmt->child->desc->value.base == 15 || stmt->child->desc->dest.base == 15) && (stmt->child->type & 0xe0) == 0 && (stmt->child->type & 0xf8) <= 8 && (stmt->child->next->desc->value.type & 0x1f) == 1 && stmt->child->next->desc->value.base == 3) g_last_chosen_reg = 3;\n  number_symx = old_setting(\"GEN_OLD_LAST\") & 4096 ? old_pointer(stmt) : 0;\n  if (number_symx && !saved_number && ((stmt->child->desc->value.type & 0x1f) == 2 || (stmt->child->desc->value.type & 0x1f) == 8) && stmt->child->desc->value.base > 0 && stmt->child->desc->value.base < 4) number_held = stmt->child->desc->value.base;\n"),
    ('shcgen','generate_statement_expression','  old_tables = 0;\n','  int saved_number;\n  old_tables = 0;\n'),
    ('shcgen','generate_ordinary_call','// entry: ','extern int old_tables;\n// entry: '),
    ('shcgen','end_function_code',"  if (g_exit_record_dropped != '\\0') {\n","  if (g_exit_record_dropped != '\\0' && old_setting(\"GEN_OLD_FOREVER\") == 0) {\n"),
    ('shcgen','emit_psd_instruction','  if (((op == 0x81) && ((src->type & 0x1f) == 7)) &&','  if (((op == 0x81 && old_setting("GEN_OLD_OR0") == 0) && ((src->type & 0x1f) == 7)) &&'),
    ('shcgen','generate_ordinary_call','  invalidate_register_contents(0xf000f);','  invalidate_register_contents(0xf000f); old_tables = 0;'),
    ('shcgen','generate_operator_by_template','// entry: ',"""extern int old_tables;
static void old_table(gen_node *n) {      /* an address that is a number or a symbol, added to a register: which one held it */
  gen_node *c; int k;
  if (n->op != IL_ADD || (n->type & 0xf8) != 0x40 && (n->type & 0xe0) != 0x80 || !n->child) return;
  if (old_setting("GEN_OLD_TABLE") & 4) {         /* &table[i] itself, not what is there, with a variable as the index and a table at a fixed place */
    gen_node *up = n->parent, *i = n->child;
    while (up && (up->op == IL_CAST || up->op == IL_QUALIFY || up->op == IL_AMPER || up->op == IL_ADD && up->child->next == 0)) up = up->parent;
    if (i->op == IL_AMPER || i->op == IL_CONST) i = i->next;
    while (i && (i->op == IL_CAST || i->op == IL_SL || i->op == IL_MUL)) i = i->child;
    if (up && up->op == IL_ASTER && (up->type & 0xe0) == 0x60) {        /* &table[i].array */
      while (up->parent && up->parent->op == IL_QUALIFY) up = up->parent;
      if ((up->type & 0xe0) == 0x60 || (up->type & 0xe0) == 0x80 || up->parent && up->parent->op == IL_AMPER) up = up->parent;
    }
    while (up && (up->op == IL_CAST || up->op == IL_AMPER)) up = up->parent;
    if (up && up->op != IL_ASTER && (n->child->op == IL_SL || n->child->op == IL_MUL) && (n->child->next->desc->value.type & 0x1f) == 7 && i && i->op == IL_ID) return;
  }
  for (c = n->child; c; c = c->next) {
    k = c->desc->value.type & 0x1f;
    if ((k == 7 || k == 0xd) && ((c->type & 0xf8) == 0x40 || (c->type & 0xe0) == 0x80 || c->desc->value.labels))
      for (k = 0; k < 4; k++) if (n->desc->regs_2c[k] > 0 && n->desc->regs_2c[k] < 4 && (k > 1 || n->desc->regs_2c[1] <= 0 || k == (c != n->child))) old_tables |= 1 << n->desc->regs_2c[k];
  }
}
// entry: """),
    # GEN_OLD_LEFT 1024: a loaded address plus a variable goes to the address's register, also where the variable isn't used
    # again, if a value is stored there that has yet to be loaded
    # GEN_OLD_LEFT 512: a number added to `x >> 16` to `x >> 23` goes to a register of its own
    ('shcgen','generate_operator_by_template',"LAB_00423356:\n","LAB_00423356:\n  if (left_opnd->desc->opnd_class == '\\0' && fresh_sum(node)) { left_opnd->desc->opnd_class = '\\x01'; reselect = 1; }\n  if (keep_right(node)) { right->desc->opnd_class = '\\x01'; reselect = 1; }\n"),
    ('shcgen','generate_operator_by_template','extern int old_tables;\n',"""static int keep_right(gen_node *n) {
  gen_node *l = n->child, *r = l ? l->next : 0, *up = n, *v;
  if (!(old_setting("GEN_OLD_LEFT") & 1024) || n->op != IL_ADD || n->type != 0x1c || !r || r->desc->opnd_class != '\\0' || l->desc->opnd_class != '\\x03') return 0;
  if ((r->desc->value.type & 0x1f) != 1 || (unsigned char)r->desc->value.base < 4) return 0;
  while (up->parent && up->parent->child == up && (up->parent->op == IL_CAST || up->parent->op == IL_ADD || up->parent->op == IL_AMPER || up->parent->op == IL_ASTER || up->parent->op == IL_QUALIFY)) up = up->parent;
  if (!up->parent || up->parent->op != IL_ASSIGN || up->parent->child != up) return 0;
  for (v = up->next; v && v->op == IL_CAST; v = v->child) ;
  return v && (v->op == IL_ASTER || v->op == IL_QUALIFY);
}
static int fresh_sum(gen_node *n) {
  gen_node *s = n->child, *c;
  if (!(old_setting("GEN_OLD_LEFT") & 512) || n->op != IL_ADD || !s || !s->next || s->next->op != IL_CONST) return 0;
  while (s->op == IL_CAST && s->child) s = s->child;
  if (s->op != IL_SR || !(c = s->child->next) || c->op != IL_CONST) return 0;
  if ((s->desc->value.type & 0x1f) != 1 || (unsigned char)s->desc->value.base > 3) return 0;
  return c->desc->value.disp >= 16 && c->desc->value.disp < 24;
}
extern int old_tables;
"""),
    # GEN_OLD_FAR: in `a->x += a->y`, both too far off for a displacement, y may have r0 though x's address has it; so y is loaded first
    ('shcgen','generate_operator_by_template','// entry: ',"""static int old_far(gen_node *n, gen_node *l, gen_node *r) {
  int off;
  if (!(old_setting("GEN_OLD_FAR") & 1) || n->op < IL_A_ADD || n->op > IL_A_OR || (l->desc->value.type & 0x1f) != 9 || !(l->desc->temp_regs & 1)) return 0;
  while (r->op == IL_CAST && r->child) r = r->child;
  if (old_setting("GEN_OLD_FAR") & 2 && r->op == IL_ID && r->lreg == 0 && r->symx > 0 && (r->type & 0xe0) == 0 && (r->type & 0xf8) <= 8) return 1;
  if (r->op == IL_QUALIFY) { gen_node *q = r->child; for (off = r->val2; q && q->op == IL_QUALIFY; q = q->child) off += q->val2; }     /* a struct in a struct: `a->hit.d` */
  return r->op == IL_QUALIFY && off > ((r->type & 0xe0) == 0 ? (r->type & 0xf8) == 8 ? 30 : (r->type & 0xf8) == 0 ? 15 : 60 : 60);
}
// entry: """),
    # GEN_OLD_FAR 4: with x on the stack, x itself is still loaded before y
    ('shcgen','emit_node_operands_and_template','// entry: ','gen_node *old_early;\n// entry: '),
    ('shcgen','emit_node_operands_and_template','    for (; n != iVar4; n = n + step) {\n',"""    if (step == -1 && old_setting("GEN_OLD_FAR") & 4 && node->op >= IL_A_ADD && node->op <= IL_A_OR && (node->child->desc->value.type & 0x1f) == 9) {
      gen_node *x = node->child;
      while (x->op == IL_QUALIFY && x->child) x = x->child;
      if (x->op == IL_ASTER && x->child && x->child->op == IL_ID && x->child->lreg == 0 && x->child->symx > 0) { emit_node_code(x->child); old_early = x->child; }
    }
    for (; n != iVar4; n = n + step) {
"""),
    ('shcgen','emit_node_code','// entry: ','extern gen_node *old_early;\n// entry: '),
    ('shcgen','emit_node_code','  or_index_owner = OR_INDEX_BEGIN(node);\n','  if (node == old_early) { old_early = 0; return; }\n  or_index_owner = OR_INDEX_BEGIN(node);\n'),
    # GEN_OLD_FAR 2: the same where y is a char or short on the stack
    ('shcgen','try_evaluate_right_operand_first','// entry: ',"""static int old_short(gen_node *n) {
  while (n->op == IL_CAST && n->child) n = n->child;
  return old_setting("GEN_OLD_FAR") & 2 && n->op == IL_ID && n->lreg == 0 && n->symx > 0 && (n->type & 0xe0) == 0 && (n->type & 0xf8) <= 8;
}
// entry: """),
    ('shcgen','try_evaluate_right_operand_first','  if (((node->desc->flags2 & 0x40) == 0) && (node->op != IL_ARG)) {\n','  if (((node->desc->flags2 & 0x40) == 0 || old_setting("GEN_OLD_FAR") & 1 && node->op >= IL_A_ADD && node->op <= IL_A_OR && (left->desc->value.type & 0x1f) == 9 && ((right->desc->value.type & 0x1f) == 1 || old_short(right))) && (node->op != IL_ARG)) {\n'),
    ('shcgen','try_evaluate_right_operand_first','        right_regs = ea_register_mask(op);\n','        if (old_setting("GEN_OLD_FAR") & 1 && node->op >= IL_A_ADD && node->op <= IL_A_OR && (left->desc->value.type & 0x1f) == 9 && ((right_desc->value.type & 0x1f) == 1 || old_short(right))) op = &right_desc->value;\n        right_regs = ea_register_mask(op);\n'),
    ('shcgen','generate_operator_by_template','      right->desc->busy_regs = left_opnd->desc->busy_regs;\n','      right->desc->busy_regs = left_opnd->desc->busy_regs;\n      if (old_far(node,left_opnd,right)) right->desc->busy_regs &= ~1;\n'),
    ('shcgen','generate_operator_by_template',"\n  RIGHT_FIRST_DROP_PENDING();","\n  if (old_setting(\"GEN_OLD_TABLE\")) old_table(node);\n  RIGHT_FIRST_DROP_PENDING();"),
    # GEN_OLD_JUMPREG 32: nor does the one of a conditional branch
    ("shcgen", "prepare_comparison_node",
     """    reg = choose_general_register((ushort)excluded,mask,cVar2);
""",
     """    { char old_last; gen_node *step = node->child;       /* GEN_OLD_LAST 512: so it does in `if (--x->n <= 0)` */
    while (step && step->op == IL_CAST) step = step->child;
    if (old_setting("GEN_OLD_LAST") & 512 && step && !(node->child->next && node->child->next->op == IL_CONST && node->child->next->val != 0) && (step->type & 0xe0) == 0 && (step->type & 0xf8) <= 8 && (step->op >= IL_PRI && step->op <= IL_POD || step->op == IL_A_ADD || step->op == IL_A_SUB) && step->child && ((step->child->desc->value.type & 0x1f) == 9 || step->child->desc->mem_ea && (step->child->desc->mem_ea->type & 0x1f) == 9)) g_last_chosen_reg = 0;
    old_last = g_last_chosen_reg;
    reg = choose_general_register((ushort)excluded,mask,cVar2);
    if (old_setting("GEN_OLD_JUMPREG") & 32) g_last_chosen_reg = old_last; }
"""),
    # GEN_OLD_AND: x & n with x just computed, in r0, and n from 0 to 255 is done there (and #n,r0), whatever register the result is wanted in:
    # 1: a short or char, to be extended; 2: any
    ("shcgen", "generate_operator_by_template", """  RIGHT_FIRST_IN_OPERATOR(1);
  reselect = """, """  if (old_setting("GEN_OLD_AND") && node->op == IL_B_AND && ((node->desc->dest.type & 0x1f) == 1 && node->desc->dest.base != 0 || node->desc->pref_regs && !(node->desc->pref_regs & 1)) && right && right->op == IL_CONST &&
      right->val >= 0 && right->val < 256 && left_opnd->desc->opnd_class == 0 &&
      (old_setting("GEN_OLD_AND") & 2 || node->parent && node->parent->op == IL_CAST)) {
    ea *in = left_opnd->desc->mem_ea;
    if (in == (ea *)0x0 || (in->type & 0x1f) == 0) in = &left_opnd->desc->dest;
    if ((in->type & 0x1f) == 0) in = &left_opnd->desc->value;
    if ((in->type & 0x1f) == 1 && in->base == 0) { node->desc->dest.type = 0; node->desc->target_regs = 0; node->desc->pref_regs = 1; }
  }
  RIGHT_FIRST_IN_OPERATOR(1);
  reselect = """),
    # GEN_OLD_TEST: a char or short in memory that is tested is extended first if unsigned, as one in a register is
    ("shcgen", "emit_branch_on_node_value",
     """        entries = (tmpl_entry *)&g_test_short_mem_entries;
""",
     """        static const ushort old_entries[4][6] = {{0xc00,0,0xa8,0x67,0x68,0},{0x1700,0,0x67,0x67,0xfa,0},{0x85,0,0x67,0x67,0xfa,0},{0xff00,0,0xfa,0xfa,0xfa,0}};
        entries = old_setting("GEN_OLD_TEST") ? (tmpl_entry *)old_entries : (tmpl_entry *)&g_test_short_mem_entries;
"""),
    # GEN_OLD_RELOAD: with GEN_RELOAD, the last reference to a variable in memory that a register still holds reads it again, 1: into another register
    ("shcgen", "find_register_holding_variable",
     """  if (RELOAD_LAST_USE(node)) {
    return -1;""",
     """  if (RELOAD_LAST_USE(node)) {
    if (old_setting("GEN_OLD_RELOAD") & 1 && !is_fpr)
      for (reg = 0; reg < 4; reg++) {
        slot = contents + reg;
        if (slot->u.lreg == -(short)lreg && (slot->flags & 0x40) == 0 && (int)node->symx == slot->value && slot->type == type) { g_last_chosen_reg = (char)reg; break; }
      }
    return -1;"""),
    # GEN_MUL_L 8: a product that is made a short or a char is still muls.w
    ('shcgen','mul_fits_16bit_multiply','(shcgen_knob_mul_l() & 1) ? 0','(shcgen_knob_mul_l() & 1 && !cut_product(node)) ? 0'),
    ('shcgen','mul_fits_16bit_multiply','// entry: 00421ea0\n','int cut_product(gen_node *n) { n = n->parent; return shcgen_knob_mul_l() & 8 && n && n->op == IL_CAST && (n->type & 0xf8) == 8; }\n// entry: 00421ea0\n'),
    ('shcgen','prepare_cast_node','(shcgen_knob_mul_l() & 4) ? 0','(shcgen_knob_mul_l() & 4 && !cut_product(node->parent)) ? 0'),
    ('shcgen','prepare_cast_node','// entry: 004037e0\n','extern int cut_product(gen_node *n);\n// entry: 004037e0\n'),
    # GEN_OLD_VALUE: the value of (v = m), where m isn't in a register, is v, read again, not the scratch register it went through:
    # 1: m in memory, 2: m a constant; 4: not in u = v = m; 8: in u = v = constant, with v a variable by itself and not on the stack,
    # it is the register
    ("shcgen", "generate_assign_node",
     """LAB_0040dfd7:
  if (left_reg_handed_over) {""",
     """  if (node->parent && node->desc->usage != 0 && node->desc->tmpl && node->desc->tmpl->result == 3 && ((right->desc->value).type & 0x1f) != 1 &&
      ((left->desc->value).type & 0x1f) != 1 && old_setting("GEN_OLD_VALUE") & (right->op == IL_CONST ? 2 : 1) && !(old_setting("GEN_OLD_VALUE") & 64 && node->parent->op == IL_ASTER && left->op == IL_ID && left->symx >= 0 && (right->op == IL_ASTER || right->op == IL_QUALIFY || right->op == IL_ID)) &&
      !(old_setting("GEN_OLD_VALUE") & (right->op == IL_CONST && left->op == IL_ID && (left->desc->value).base != 15 && (left->desc->value).base != 'l' ? 12 : 4) && node->parent->op == IL_ASSIGN)) {
    ea *from = left->desc->mem_ea;
    if (!from || !(from->type & 0x1f)) from = &left->desc->dest;
    if (!(from->type & 0x1f)) from = left->desc->flags2 & 8 ? &g_ea_pop : &left->desc->value;
    node->desc->busy_regs = left->desc->busy_regs;
    node->desc->frame_top = left->desc->frame_top;
    copy_ea_into(&node->desc->value,from);
    node->desc->opnd_class = left->desc->opnd_class;
  }
LAB_0040dfd7:
  if (left_reg_handed_over) {"""),
    # GEN_OLD_VALUE 32: so it is if m is a variable in a register, v a variable on the stack, and the value an address that gets a number added
    # for an argument: m is stored as it is. An array at the start of what p points to is p here
    ("shcgen", "generate_assign_node","  dispatch_and_finalize_code_node(left);\n  if (left->op != IL_B_QUALIFY) {\n","""  dispatch_and_finalize_code_node(left);
  if (old_setting("GEN_OLD_VALUE") & 32 && node->parent && node->desc->usage != 0 && node->parent->op == IL_ADD && node->next && node->next->op == IL_CONST && (node->parent->desc->pref_regs & 0xf0) && left->op == IL_ID && ((left->desc->value).type & 0x1f) == 8 && (left->desc->value).base == 'l' &&
      right->op == IL_QUALIFY && right->val2 == 0 && (right->type & 0xe0) == 0x80 && right->child->op == IL_ASTER && right->child->child->op == IL_ID) {
    gen_node *at = right->child->child;             /* the address of p's first member is p */
    at->desc->usage = right->desc->usage; at->parent = node; at->next = right->next; left->next = at; right = at;
  }
  if (left->op != IL_B_QUALIFY) {
"""),
    ("shcgen", "generate_assign_node","  apply_template_to_node(node,node->desc->tmpl,'\\x10',(ea *)0x0,(ea *)0x0,uVar4,account_node);\n","""  { int reread = old_setting("GEN_OLD_VALUE") & 32 && node->parent && node->desc->usage != 0 && node->parent->op == IL_ADD && node->next && node->next->op == IL_CONST && (node->parent->desc->pref_regs & 0xf0) && left->op == IL_ID && ((left->desc->value).type & 0x1f) != 1 &&
      ((left->desc->value).base == 15 || (left->desc->value).base == 'l') && ((right->desc->value).type & 0x1f) == 1 && (right->desc->value).base > 7;
    apply_template_to_node(node,node->desc->tmpl,'\\x10',(ea *)0x0,(ea *)0x0,uVar4,account_node);
    if (reread) {
      node->desc->busy_regs = left->desc->busy_regs;
      node->desc->frame_top = left->desc->frame_top;
      copy_ea_into(&node->desc->value,&left->desc->value);
      node->desc->opnd_class = left->desc->opnd_class;
      if (!(node->parent->desc->pref_regs & node->desc->busy_regs)) {
        int reg = 4; while (!(node->parent->desc->pref_regs >> reg & 1)) reg++;        /* and as part of an address it is read into the register that is wanted */
        fill_ea(&node->desc->dest,'\\x01',(char)reg,-1,'\\0',0,(label_ref *)0x0);
        node->desc->opnd_class = 0;
        node->desc->busy_regs |= 1 << reg; node->desc->temp_regs |= 1 << reg; g_used_gpr_mask = g_used_gpr_mask | 1 << reg;
      }
    }
  }
"""),
    # ASM_OLD_ISSUE, what isn't an access to memory for the scheduler's rule about addresses: 8192: @-r; 16384: @r+; 32768: a multiplication;
    # 65536: any store; 2097152: a load through @(r0,rn), unless what was taken just before it was an access or a constant's load;
    # 8388608: that constant only if its round of the scheduler goes on
    ('shcasm','pipeline_entry_uses_memory_stage',"\n\nint __cdecl pipeline_entry_uses_memory_stage","\n\nint asm_last_memory;    /* what was taken last was an access to memory, or a constant's load */\nint __cdecl pipeline_entry_uses_memory_stage"),
    ('shcasm','commit_scheduled_pipeline_entry',"\n\nint __cdecl commit_scheduled_pipeline_entry","\n\n#include \"ready_wave.h\"\nextern int asm_last_memory;\nextern unsigned asm_last_set, asm_last_used, asm_before_set, asm_before_used;\nint __cdecl commit_scheduled_pipeline_entry"),
    ('shcasm','commit_scheduled_pipeline_entry',"  op_code = g_pipeline_window[index].rec.op;\n","""  op_code = g_pipeline_window[index].rec.op;
  asm_last_set = OP_BEND < op_code && op_code < OP_DUMMY_1C || op_code == OP_FLABEL || op_code == OP_CLABEL || op_code == OP_DLABEL || op_code == OP_C_JMP || op_code == OP_B_ASM ||
    op_code == OP_BT || op_code == OP_BF || op_code == OP_BT_S || op_code == OP_BF_S || op_code == OP_BRA || old_setting("ASM_OLD_RESULT") & 64 && pipeline_entry_uses_memory_stage(index) &&
      !(old_setting("ASM_OLD_RESULT") & 256 && (unsigned)g_pipeline_window[index].rec.ea1 > 0xffff && (g_pipeline_window[index].rec.ea1->type & 0x1f) == 10) ? 0 :
    g_pipeline_window[index].setreg[0] & ~g_register_bit_masks[15];
  { static unsigned set, used; int on = old_setting("ASM_OLD_RESULT") & 128 && asm_last_set;
    asm_before_set = on ? set : 0; asm_before_used = on ? used : 0; asm_last_used = used = g_pipeline_window[index].refreg[0];
    set = OP_BEND < op_code && op_code < OP_DUMMY_1C || op_code == OP_FLABEL || op_code == OP_CLABEL || op_code == OP_DLABEL || op_code == OP_C_JMP || op_code == OP_B_ASM ||
      op_code == OP_BT || op_code == OP_BF || op_code == OP_BT_S || op_code == OP_BF_S || op_code == OP_BRA || op_code == OP_JSR || op_code == OP_BSR ? 0 : g_pipeline_window[index].setreg[0] & ~g_register_bit_masks[15]; }
  { ea *q[2]; int k; q[0] = g_pipeline_window[index].rec.ea1; q[1] = g_pipeline_window[index].rec.ea2; asm_last_memory = 0;
    for (k = 0; k < 2; k++) if ((unsigned)q[k] > 0xffff) { int kind = q[k]->type & 0x1f; if (kind != 1 && kind != 5 && kind != 6 && kind != 7 && kind != 15 && kind != 16) asm_last_memory = kind == 10 ? 2 : 1; }
    if (asm_last_memory == 2 && old_setting("ASM_OLD_ISSUE") & 8388608) {
      for (k = 0; k < READY_WAVE_COUNT((short)g_pipeline_window_last_index); k++) { int i = READY_WAVE_INDEX(k);
        if (i != index && g_pipeline_window[i].count == 0 && g_pipeline_window[i].next == -1 && g_pipeline_window[i].rec.op != OP_DUMMY_00) break; }
      if (k == READY_WAVE_COUNT((short)g_pipeline_window_last_index)) asm_last_memory = 0; } }
"""),
    ("shcasm", "pipeline_entry_uses_memory_stage",
     """  return uses_memory;""",
     """  {
    int old = old_setting("ASM_OLD_ISSUE"), op = g_pipeline_window[index].rec.op;
    ea *from = g_pipeline_window[index].rec.ea1, *to = g_pipeline_window[index].rec.ea2;
    if (old & 262144 && op == OP_ADD && to && (to->type & 0x1f) == 1 && to->base == REG_R15 && from && from->disp > 0) return 1;
    if (old & 8192 && to && (to->type & 0x1f) == 3) return 0;
    if (old & 16384 && from && (from->type & 0x1f) == 4) return 0;
    if (old & 32768 && (op == OP_MUL || op == OP_MULS || op == OP_MULU)) return 0;
    if (old & 65536 && from && (from->type & 0x1f) == 1) return 0;
    if (old & 2097152 && from && (from->type & 0x1f) == 9 && !asm_last_memory) return 0;
  }
  return uses_memory;"""),
    # PEP_OLD_POOL 1: the 1994 compiler writes its constants much sooner. The limits are the known ones, but the one for words
    # holds for longs too, and a routine's start and end, a return, a constant and an access to the stack count for more. The sizes were
    # 8: in a routine, behind constants, the limit for longs is 5.0's, except from the routine's start and where there is a word; 16: a word behind the
    # last jump doesn't count if that was past the limit; 32: it never does.
    # solved for from where the library has its constants. PEP_POOL_BEGUN: what the file has before its first routine here;
    # PEP_POOL_EACH: before each routine, to measure one whose neighbours in its file are not known.
    ("shcpep", "decide_literal_pool_placement",
     """  local_4 = (uint)sVar1;""",
     """  local_4 = (uint)sVar1;
  { static int begun; if (!begun) { begun = 1; g_pool_carried_code_bytes = pool_size("PEP_POOL_BEGUN", g_pool_carried_code_bytes); } }     /* what the file has before its first routine */
  { char *each = getenv("PEP_POOL_EACH"); if (each && op == OP_ENTER) g_pool_carried_code_bytes = atoi(each) - _g_pool_carried_literal_bytes; }     /* the same before each */
  if (old_setting("PEP_OLD_COUNT") & 8) {     /* a jump back to a label that is known by now */
    if (op == OP_ENTER) memset(known_label, 0, sizeof known_label);
    if ((op == OP_LABEL || op == OP_CLABEL) && *(short *)&rec->ea1 > 0) known_label[*(short *)&rec->ea1] = 1;
  }
  if (old_setting("PEP_OLD_POOL")) {
    if (op == OP_ENTER) { local_4 = 60; if (old_setting("PEP_OLD_POOL") & 8) g_pool_segment_has_word = g_pool_carried_has_word = 1; }
    if (op == OP_EXIT) local_4 = 52;
    if (op == OP_RETURN) local_4 = count_saved_registers((short)g_current_aux_index) < 2 ? 24 : 20;
    if (op == OP_MOV_LOC) local_4 = old_setting("PEP_OLD_POOL") & 4 && rec->ea2 && (rec->ea2->type & 0x1f) == 1 && (rec->flg & 7) == 2 &&
      !(old_setting("PEP_OLD_POOL") & 256 && rec->sptravel) ? 10 : 8;     /* 4: a long read from the stack; 256: not while something is pushed */
    if (old_setting("PEP_OLD_COUNT") & 4 && op == OP_MOV_LOC && local_4 == 10 && ALL_ON_STACK) local_4 = rec->ea2->base == 3 ? 6 : 8;     /* in a routine that keeps all on the stack a long read into r3 is 6, another 8 */
    if (op == OP_MOVA_LC) local_4 += 2;
    if (op == OP_MOVI) local_4 = 4;
    { ea *from = rec->ea1, *into = rec->ea2;     /* 512: a read from the stack counts 2 while something is pushed; 1024: and taking that back 4 */
      if ((unsigned)from > 0xffff && (from->type & 0x1f) == 4 && from->base == 15) { if (old_setting("PEP_OLD_POOL") & 1024) local_4 = 4; }
      else if (old_setting("PEP_OLD_POOL") & 512 && op == OP_MOV_LOC && rec->sptravel && (unsigned)into > 0xffff && (into->type & 0x1f) == 1) local_4 = 2;
    }
    if (old_setting("PEP_OLD_COUNT") & 1 && op == OP_MOV_LOC && rec->sptravel && (unsigned)rec->ea1 > 0xffff && (rec->ea1->type & 0x1f) == 1 && rec->ea1->base < 4)
      local_4 += 2;     /* a scratch register kept on the stack while something is pushed: 10 */
    if (old_setting("PEP_OLD_POOL") & 8192) {     /* `movt / add #-1 / neg` counts 2 in all */
      static int seen, called;
      if (op == OP_CALL) called = 1;
      if (op == OP_ENTER || op == OP_JUMP || op == OP_JUMPT || op == OP_JUMPF || op == OP_LABEL || op == OP_CLABEL) called = 0;
      if (op == OP_MOVT) seen = !(called && old_setting("PEP_OLD_COUNT") & 2);     /* not behind a call, with nothing that is jumped to between them */
      else if (seen == 1 && op == OP_ADD && (rec->ea1->type & 0x1f) == 7 && rec->ea1->disp == -1) seen = 2;
      else { if (seen == 2 && op == OP_NEG) local_4 = -2; seen = 0; }
    }
  }"""),
    ("shcpep", "decide_literal_pool_placement",
     """(iVar2 = PEPK(LIM_L, 0x3fc), g_pool_segment""",
     """(iVar2 = old_setting("PEP_OLD_POOL") && !(old_setting("PEP_OLD_POOL") & 8) ? 0x1fe : PEPK(LIM_L, 0x3fc), !(old_setting("PEP_OLD_POOL") & 16 && (old_setting("PEP_OLD_POOL") & 32 || (int)(g_pool_carried_code_bytes + _g_pool_carried_literal_bytes) > 0x1ce)) && g_pool_segment"""),
    ("shcpep", "decide_literal_pool_placement",
     """if (PEPK(FORCE_L, 0x3cc) < (int)""",
     """if ((old_setting("PEP_OLD_POOL") ? 0x1ce : PEPK(FORCE_L, 0x3cc)) < (int)"""),
    ("shcpep", "decide_literal_pool_placement",
     """uint __cdecl decide_literal_pool_placement(psd *rec,FILE *lit_out)
""",
     """#define ALL_ON_STACK (!(g_aux_record_table[g_current_aux_index].saved_regs & 0x7e00) && g_aux_record_table[g_current_aux_index].frame_size && g_aux_record_table[g_current_aux_index].asb_word > 100)
#include <string.h>
char known_label[32768];
static int pool_size(const char *name, int usual) { char *v = getenv(name); return v ? atoi(v) : usual; }

uint __cdecl decide_literal_pool_placement(psd *rec,FILE *lit_out)
"""),
    # and no constant is shared: each counts its bytes again, wherever it is used
    ("shcpep", "find_pool_literal",
     """int __cdecl find_pool_literal(""",
     """/* a long routine that has variables on the stack and saves no register for one: with more than 250 uses it wasn't optimised. asb_word counts its statements */
#define ALL_ON_STACK (!(g_aux_record_table[g_current_aux_index].saved_regs & 0x7e00) && g_aux_record_table[g_current_aux_index].frame_size && g_aux_record_table[g_current_aux_index].asb_word > 100)
extern char known_label[32768];
int __cdecl find_pool_literal("""),
    ("shcpep", "find_pool_literal",
     """  found = 0;
  hash = value;""",
     """  if (old_setting("PEP_OLD_POOL") & 2 && !(old_setting("PEP_OLD_POOL") & 2048 && !labels) && !(old_setting("PEP_OLD_COUNT") & 4 && ALL_ON_STACK)) return 0;     /* 2048: plain numbers are, addresses not */
  if (old_setting("PEP_OLD_COUNT") & 8 && ALL_ON_STACK && labels && labels->labno1 > 0 && labels->labno1 < 32768 && known_label[labels->labno1]) return 1;
  found = 0;
  hash = value;"""),
    # ASM_OLD_RESULT, whose result the next instruction doesn't use if there is another one, as with a loaded register: 1: a shift by one;
    # 2: the other shifts; 4: an addition; 8: any other that works on registers alone; 16: only where the next address isn't a multiple of 4
    ("shcasm", "commit_scheduled_pipeline_entry",
     """    g_pipeline_load_result_regs[1] = 0;
    g_pipeline_load_result_regs[0] = 0;
  }""",
     """    int old = old_setting("ASM_OLD_RESULT"), kind = op_code == OP_SHAL || op_code == OP_SHAR || op_code == OP_SHLL || op_code == OP_SHLR ? 1 :
      op_code == OP_SHLL2 || op_code == OP_SHLR2 || op_code == OP_SHLL8 || op_code == OP_SHLR8 || op_code == OP_SHLL16 || op_code == OP_SHLR16 ? 2 : op_code == OP_ADD ? 4 : 8;
    if (old & 16 && !((g_pipeline_code_offset ^ (old_setting("ASM_OLD_ISSUE") & 1024 ? 2 : 0)) & 3)) old = 0;
    g_pipeline_load_result_regs[1] = old & kind ? g_pipeline_window[index].setreg[1] & ~g_register_bit_masks[0] : 0;
    g_pipeline_load_result_regs[0] = old & kind ? g_pipeline_window[index].setreg[0] : 0;
  }"""),
    # ASM_OLD_SHIFTS=1: that two shifts both set the T bit keeps neither behind the other, where nothing but a comparison's branch reads T
    ("shcasm", "build_pipeline_dependency_graph",
     """  g_pipeline_edge_count = 0;
""",
     """  g_pipeline_edge_count = 0;
  if (old_setting("ASM_OLD_SHIFTS")) {
    int last = (short)g_pipeline_window_last_index, k, read = 0;
    psd_op op = g_pipeline_window[last].rec.op, cmp = last ? g_pipeline_window[last - 1].rec.op : OP_DUMMY_00;
    if ((op == OP_BT || op == OP_BF || op == OP_BT_S || op == OP_BF_S) && (cmp == OP_TST || (OP_CMP_EQ <= cmp && cmp <= OP_CMP_STR))) last--;
    for (k = 0; k <= last; k++) if (g_pipeline_window[k].refreg[1] & g_register_bit_masks[0]) read = 1;
    if (!read) for (k = 0; k <= last; k++) {
      op = g_pipeline_window[k].rec.op;
      if (op == OP_SHAL || op == OP_SHAR || op == OP_SHLL || op == OP_SHLR) g_pipeline_window[k].setreg[1] &= ~g_register_bit_masks[0];
    }
  }
"""),
    # ASM_OLD_FULL, where the scheduler's 32 entries (the routine's label is one) end in the middle of a block: 1: it takes the addresses
    # after them for 2 more than they are; 2: the last instruction that sets T, and all behind it, stay where they are. Without one, all do
    ("shcasm", "mark_pipeline_tail_barrier",
     """  last_index = (short)g_pipeline_window_last_index;
""",
     """  last_index = (short)g_pipeline_window_last_index;
  static int full, full_label;
  if (old_setting("ASM_OLD_FULL") & 1) {
    if (full && g_pipeline_window[0].rec.op > OP_DUMMY_1C) g_pipeline_code_offset += 2;
    full = last_index == 31; full_label = g_pipeline_window[0].rec.op < OP_DUMMY_1C;
  }
  if (old_setting("ASM_OLD_FULL") & 2 && last_index == 31) {
    psd_op op = g_pipeline_window[31].rec.op;
    if (op != OP_BRA && op != OP_BT && op != OP_BF && op != OP_BSR && op != OP_BT_S && op != OP_BF_S && op != OP_BSRF && op != OP_BRAF && op != OP_JSR &&
        op != OP_JMP && op != OP_RTS && op != OP_RTE && op != OP_TRAPA && op != OP_B_ASM && op != OP_C_JMP) {
      int k = 31;
      if (!g_pipeline_window_ends_block) while (k > 0 && !(g_pipeline_window[k].setreg[1] & g_register_bit_masks[0])) k--;
      else k = 0;
      if (k && (old_setting("ASM_OLD_FULL") & 4 && full_label || old_setting("ASM_OLD_FULL") & 8)) full = 0;
      if (getenv("PHASE_LOG")) {
        FILE *f = fopen(getenv("PHASE_LOG"), "a");
        if (f) { fprintf(f, "full: %d stays, first %x last %x\\n", k, g_pipeline_window[0].rec.op, op); fclose(f); }
      }
      for (; k <= 31; k++) {
        g_pipeline_window[k].setreg[0] = g_pipeline_window[k].setreg[1] = 0xffffffff;
        g_pipeline_window[k].flags |= 0x4000;
      }
    }
    else if (old_setting("ASM_OLD_FULL") & 16) full = 0;     /* 16: the block ends there by itself */
  }
"""),
]
# in a file of its own: the table of addresses takes the start of a file's code for the routine the file is named after
OLDC='int old_setting(const char *);\n'
OLDF='#include <stdlib.h>\nint old_setting(const char *n) { const char *v = getenv(n); return v ? atoi(v) : 0; }\n'


def build(st):
    D=W/st; shutil.rmtree(D,ignore_errors=True); (D/'o').mkdir(parents=True)
    shutil.copytree(R/st/'src',D/'src'); shutil.copytree(R/st/'include',D/'include')
    f=D/'include/ghidra_stubs.h'; t=f.read_text(encoding='latin1'); a='#if _MSC_VER < 1300'; assert t.count(a)==1
    f.write_text(t.replace(a,'#if defined(_MSC_VER) && _MSC_VER < 1300'),encoding='latin1')
    for f in D.glob('src/*.c'):
        t=f.read_text(encoding='latin1')
        n=t.replace('__asm { mov eax,[ebp+4] } __asm { mov ra_,eax }','ra_ = (unsigned)__builtin_return_address(0);').replace('__asm { mov fp,ebp }','fp = (unsigned *)__builtin_frame_address(0);')
        if n!=t: f.write_text(n,encoding='latin1')
    if st=='shcmdl':     # wibo's setjmp is of no use to a MinGW program: ours keeps ebx esi edi ebp esp and the return address
        for f in D.glob('src/*.c'):
            t=f.read_text(encoding='latin1')
            if '#include <setjmp.h>' in t:
                f.write_text(t.replace('#include <setjmp.h>','#include <setjmp.h>\n#undef setjmp\n#undef longjmp\nint our_setjmp(void *) __attribute__((returns_twice)); void our_longjmp(void *,int) __attribute__((noreturn));\n#define setjmp(b) our_setjmp(b)\n#define longjmp(b,v) our_longjmp(b,v)'),encoding='latin1')
        (D/'src/_setjmp.c').write_text('''__asm__(".text\\n.globl _our_setjmp\\n_our_setjmp:\\n movl 4(%esp),%eax\\n movl %ebx,(%eax)\\n movl %esi,4(%eax)\\n movl %edi,8(%eax)\\n movl %ebp,12(%eax)\\n leal 4(%esp),%ecx\\n movl %ecx,16(%eax)\\n movl (%esp),%ecx\\n movl %ecx,20(%eax)\\n xorl %eax,%eax\\n ret\\n"
".globl _our_longjmp\\n_our_longjmp:\\n movl 4(%esp),%edx\\n movl 8(%esp),%eax\\n testl %eax,%eax\\n jne 1f\\n incl %eax\\n1: movl (%edx),%ebx\\n movl 4(%edx),%esi\\n movl 8(%edx),%edi\\n movl 12(%edx),%ebp\\n movl 16(%edx),%esp\\n jmp *20(%edx)\\n");\n''')
    (D/'src/_oldsetting.c').write_text(OLDF)
    for stage,name,a,b in OLD:
        if stage!=st: continue
        f,=D.glob('src/*_%s.c'%name); t=f.read_text(encoding='latin1'); assert t.count(a)==1,(name,a)
        t=t.replace(a,b)
        if OLDC not in t: i=t.index('\n',t.rindex('\n#include')+1); t=t[:i]+'\n'+OLDC+t[i:]
        f.write_text(t,encoding='latin1')
    def cc(f):
        renamed=[]
        while 1:
            p=subprocess.run([CC,*FL,'-I',str(D/'include'),'-I',str(D/'src'),'-o',str(D/'o'/(f.stem+'.o')),str(f)],capture_output=True,text=True)
            c=[x for x in set(re.findall(r"error: conflicting types for .(\w+)",p.stderr)) if x not in renamed]
            if p.returncode==0 or not c: return f.name,p.returncode,p.stderr,renamed
            # declared f(), defined with char or short parameters: hide the declaration from the file that defines it
            L=f.read_text(encoding='latin1').split('\n'); inc=[i for i,l in enumerate(L) if l.startswith('#include')]
            L[inc[-1]+1:inc[-1]+1]=['#undef '+x for x in c]; L[inc[0]:inc[0]]=['#define %s %s__declared'%(x,x) for x in c]
            f.write_text('\n'.join(L),encoding='latin1'); renamed+=c
    src=sorted(D.glob('src/*.c'))
    with ThreadPoolExecutor(4) as ex: r=list(ex.map(cc,src))
    bad=[x for x in r if x[1]]; print(st,len(src),'files',sum(bool(x[3]) for x in r),'had declarations hidden',len(bad),'failed')
    for b in bad: print(b[0],'\n'.join(l for l in b[2].splitlines() if 'error' in l)[:600])
    if bad: return False
    def ld():
        return subprocess.run([CC,'-static','-o',str(D/(st+'.exe')),*sorted(str(D/'o'/(s.stem+'.o')) for s in src),'-Wl,--image-base=0x10000000','-Wl,--disable-dynamicbase','-Wl,-Map='+str(D/'m.map'),'-ladvapi32','-lshell32','-luser32'],capture_output=True,text=True)
    def reloc():
        addr={}
        for l in re.sub(r'\n +(0x)',r' \1',(D/'m.map').read_text(errors='ignore')).splitlines():
            m=re.match(r'\s*\.text\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S+)',l)
            if m and int(m[2],16):
                k=re.search(r'004[0-9A-Fa-f]{5}',Path(m[3]).name)
                if k: addr.setdefault(int(k[0],16),int(m[1],16))
            m=re.match(r'\s+0x([0-9a-f]+)\s+_(\S+)$',l)
            if m:
                for k in re.finditer(r'004[0-9A-Fa-f]{5}',m[2]): addr[int(k[0],16)]=int(m[1],16)
        n=[0,0,0]; miss=[]
        def rp(m):
            a=addr.get(int(m[1],16))
            if a is None: miss.append(m[1]); return m[0]
            n[a!=int(m[2],16)]+=1; return '{ 0x%su, 0x%08Xu }'%(m[1],a)
        f=D/'src/_relocs.c'; f.write_text(re.sub(r'\{\s*0x(004[0-9A-Fa-f]{5})u,\s*0x([0-9A-Fa-f]{8})u\s*\}',rp,f.read_text())); return n[1],n[0],miss
    for i in range(4):
        p=ld()
        if p.returncode: print(p.stderr[-3500:]); return False
        moved,same,miss=reloc(); print(st,'linked; addresses moved',moved,'same',same,'not found',len(miss),miss[:8])
        if not moved: break
        print(cc(D/'src/_relocs.c')[1])
    shutil.copy(D/(st+'.exe'),OUT/'bin')
    return True


if __name__=='__main__':
    if len(sys.argv)<3: sys.exit(__doc__)
    CLONE,OUT=Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(); R=CLONE/'rebuild'; W=OUT/'work'
    stages=sys.argv[3:] or ['shcmdl','shcgen','shcpep','shcasm']; (OUT/'bin').mkdir(parents=True,exist_ok=True)
    for s in stages: (OUT/'bin'/(s+'.exe')).unlink(missing_ok=True)     # a build that fails leaves none, not Hitachi's
    for f in (CLONE/'extracted/bin').iterdir():      # what isn't built here; stages built earlier stay
        if f.is_file() and f.stem.lower() not in stages and not (OUT/'bin'/f.name).exists(): shutil.copy2(f,OUT/'bin')
    sys.exit(not all([build(s) for s in stages]))
