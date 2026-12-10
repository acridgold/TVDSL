	switch (t->back) {
	default: Uerror("bad return move");
	case  0: goto R999; /* nothing to undo */

		 /* CLAIM progress */
;
		;
		;
		;
		
	case 5: // STATE 13
		;
		p_restor(II);
		;
		;
		goto R999;

		 /* CLAIM starvation0 */
;
		;
		;
		;
		
	case 8: // STATE 13
		;
		p_restor(II);
		;
		;
		goto R999;

		 /* CLAIM turn0 */
;
		
	case 9: // STATE 1
		goto R999;

	case 10: // STATE 10
		;
		p_restor(II);
		;
		;
		goto R999;

		 /* CLAIM intent0 */
;
		
	case 11: // STATE 1
		goto R999;

	case 12: // STATE 10
		;
		p_restor(II);
		;
		;
		goto R999;

		 /* CLAIM mutex */
;
		
	case 13: // STATE 1
		goto R999;

	case 14: // STATE 10
		;
		p_restor(II);
		;
		;
		goto R999;

		 /* PROC worker */

	case 15: // STATE 2
		;
		now.turn = trpt->bup.ovals[1];
		now.want[ Index(((P0 *)_this)->id, 2) ] = trpt->bup.ovals[0];
		;
		ungrab_ints(trpt->bup.ovals, 2);
		goto R999;
;
		;
		
	case 17: // STATE 9
		;
		now.in_cs[ Index(((P0 *)_this)->id, 2) ] = trpt->bup.oval;
		;
		goto R999;

	case 18: // STATE 14
		;
		now.want[ Index(((P0 *)_this)->id, 2) ] = trpt->bup.ovals[1];
		now.in_cs[ Index(((P0 *)_this)->id, 2) ] = trpt->bup.ovals[0];
		;
		ungrab_ints(trpt->bup.ovals, 2);
		goto R999;

	case 19: // STATE 19
		;
		p_restor(II);
		;
		;
		goto R999;
	}

