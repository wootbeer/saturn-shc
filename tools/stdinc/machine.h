#ifndef _MACHINE_H_
#define _MACHINE_H_
extern int _builtin_get_imask(void), _builtin_get_cr(void), _builtin_trapa(int);
extern void _builtin_set_imask(int), _builtin_set_cr(int), _builtin_set_vbr(void **), _builtin_sleep(void);
extern void **_builtin_get_vbr(void);
#define set_imask(x) _builtin_set_imask(x)
#define get_imask() _builtin_get_imask()
#define set_cr(x) _builtin_set_cr(x)
#define get_cr() _builtin_get_cr()
#define set_vbr(x) _builtin_set_vbr(x)
#define get_vbr() _builtin_get_vbr()
#define trapa(x) _builtin_trapa(x)
#define sleep() _builtin_sleep()
#endif
