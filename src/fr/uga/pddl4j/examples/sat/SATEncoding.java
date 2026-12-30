package fr.uga.pddl4j.examples.sat;

import fr.uga.pddl4j.plan.Plan;
import fr.uga.pddl4j.plan.SequentialPlan;
import fr.uga.pddl4j.problem.Problem;
import fr.uga.pddl4j.problem.operator.Action;
import fr.uga.pddl4j.problem.operator.Condition;
import fr.uga.pddl4j.problem.operator.Effect;
import fr.uga.pddl4j.util.BitVector;
import org.sat4j.core.Vec;
import org.sat4j.core.VecInt;
import org.sat4j.specs.IVecInt;

import java.util.ArrayList;
import java.util.List;

/**
 * Encoding of a planning problem into a SAT formula (CNF), and decoding of a
 * model of this formula into a plan.
 *
 * <p>
 * We use the classical <b>linear encoding with explanatory frame axioms</b>
 * (Kautz &amp; Selman, see "Automated Planning: theory and practice", chapter 7).
 * For a plan of maximum size n, the formula contains:
 * </p>
 * <ul>
 * <li>one variable per fluent f and per time step t in [0, n]: "f is true at
 * step t";</li>
 * <li>one variable per action a and per time step t in [0, n-1]: "a is executed
 * at step t" (i.e. between the states t and t+1).</li>
 * </ul>
 *
 * <p>
 * Variable numbering (SAT4J variables start at 1):
 * </p>
 * <pre>
 *   fluent f at step t  : t * F + f + 1                    (0 &lt;= t &lt;= n)
 *   action a at step t  : (n + 1) * F + t * A + a + 1      (0 &lt;= t &lt;  n)
 * </pre>
 * <p>
 * where F is the number of fluents and A the number of actions. All the fluent
 * variables come first, then all the action variables.
 * </p>
 *
 * <p>
 * Clauses of the formula:
 * </p>
 * <ol>
 * <li>initial state: every fluent is set to its value in s0 (closed world);</li>
 * <li>goal: the positive (resp. negative) goal fluents are true (resp. false)
 * at step n. The other fluents are left free;</li>
 * <li>actions: a_t implies its preconditions at t and its effects at t+1;</li>
 * <li>explanatory frame axioms: a fluent can only change its value between t and
 * t+1 if an action that produces this change is executed at t;</li>
 * <li>action exclusion: at most one action per step (complete exclusion).
 * Because a step may also contain no action at all (the state is then left
 * unchanged by the frame axioms), the formula is satisfiable iff there is a
 * plan of <i>at most</i> n actions.</li>
 * </ol>
 */
public class SATEncoding {

    /**
     * The problem to encode.
     */
    private final Problem problem;

    /**
     * Number of fluents of the problem.
     */
    private final int nbFluents;

    /**
     * Number of actions of the problem.
     */
    private final int nbActions;

    /**
     * For each fluent f, the indices of the actions that have f in their positive
     * effects (used by the frame axioms).
     */
    private final List<List<Integer>> adders;

    /**
     * For each fluent f, the indices of the actions that really delete f, i.e.
     * that have f in their negative effects but not in their positive effects.
     */
    private final List<List<Integer>> deleters;

    /**
     * Maximum size of the plan used for the last encoding. The variable numbering
     * of the actions depends on it.
     */
    private int currentSizePlan;

    /**
     * Creates the encoding of a problem. The lists of "adders" and "deleters" of
     * each fluent are computed once here since they do not depend on the size of
     * the plan.
     *
     * @param problem the problem to encode.
     */
    public SATEncoding(Problem problem) {
        this.problem = problem;
        this.nbFluents = problem.getFluents().size();
        this.nbActions = problem.getActions().size();

        this.adders = new ArrayList<>(nbFluents);
        this.deleters = new ArrayList<>(nbFluents);
        for (int f = 0; f < nbFluents; f++) {
            adders.add(new ArrayList<>());
            deleters.add(new ArrayList<>());
        }
        for (int a = 0; a < nbActions; a++) {
            Effect eff = problem.getActions().get(a).getUnconditionalEffect();
            for (int f : Helpers.getFluentIndices(eff.getPositiveFluents())) {
                adders.get(f).add(a);
            }
            for (int f : Helpers.getFluentIndices(realNegativeEffects(eff))) {
                deleters.get(f).add(a);
            }
        }
    }

    // ==================================================================================
    // VARIABLES OF THE FORMULA
    // ==================================================================================

    /**
     * Returns the number of variables of the formula for a plan of maximum size
     * sizePlan (used to initialize the SAT solver): (n + 1) fluent layers and n
     * action layers.
     *
     * @param sizePlan the maximum size of the plan.
     * @return the number of variables.
     */
    public int getNumberOfVariables(int sizePlan) {
        return (sizePlan + 1) * nbFluents + sizePlan * nbActions;
    }

    /**
     * Returns the SAT variable that represents "fluent f is true at step t".
     *
     * @param f    the index of the fluent.
     * @param step the time step (0 &lt;= step &lt;= n).
     * @return the variable (strictly positive integer).
     */
    private int fluentVar(int f, int step) {
        return step * nbFluents + f + 1;
    }

    /**
     * Returns the SAT variable that represents "action a is executed at step t".
     *
     * @param a    the index of the action.
     * @param step the time step (0 &lt;= step &lt; n).
     * @return the variable (strictly positive integer).
     */
    private int actionVar(int a, int step) {
        return (currentSizePlan + 1) * nbFluents + step * nbActions + a + 1;
    }

    /**
     * Returns the negative effects of an effect, without the fluents that are also
     * positive effects. In PDDL, when an action adds and deletes the same fluent,
     * the add wins (the delete list is applied first), so such a fluent must not
     * be forced to false.
     *
     * @param eff the effect.
     * @return the negative fluents that are not also positive fluents.
     */
    private static BitVector realNegativeEffects(Effect eff) {
        BitVector neg = new BitVector(eff.getNegativeFluents());
        neg.andNot(eff.getPositiveFluents());
        return neg;
    }

    /**
     * Adds a clause to the formula.
     *
     * @param clauses  the formula.
     * @param literals the literals of the clause.
     */
    private static void addClause(Vec<IVecInt> clauses, int... literals) {
        clauses.push(new VecInt(literals));
    }

    // ==================================================================================
    // ENCODING
    // ==================================================================================

    /**
     * Encodes the initial state: s0 AND (AND of not f for f not in s0). One unit
     * clause per fluent.
     *
     * @param clauses the formula to which the clauses are added.
     */
    private void encodeInitialState(Vec<IVecInt> clauses) {
        BitVector init = problem.getInitialState().getPositiveFluents();
        for (int f = 0; f < nbFluents; f++) {
            addClause(clauses, init.get(f) ? fluentVar(f, 0) : -fluentVar(f, 0));
        }
    }

    /**
     * Encodes the goal at the last step n. Only the fluents mentioned in the goal
     * are constrained: the other ones can have any value in the final state.
     *
     * @param sizePlan the maximum size of the plan.
     * @param clauses  the formula to which the clauses are added.
     */
    private void encodeGoal(int sizePlan, Vec<IVecInt> clauses) {
        Condition goal = problem.getGoal();
        for (int f : Helpers.getFluentIndices(goal.getPositiveFluents())) {
            addClause(clauses, fluentVar(f, sizePlan));
        }
        for (int f : Helpers.getFluentIndices(goal.getNegativeFluents())) {
            addClause(clauses, -fluentVar(f, sizePlan));
        }
    }

    /**
     * Encodes the actions: for each step t and each action a,
     * a_t -&gt; pre(a)_t AND eff+(a)_{t+1} AND NOT eff-(a)_{t+1}, written as the
     * binary clauses (NOT a_t OR l) for each literal l.
     *
     * @param sizePlan the maximum size of the plan.
     * @param clauses  the formula to which the clauses are added.
     */
    private void encodeActions(int sizePlan, Vec<IVecInt> clauses) {
        for (int a = 0; a < nbActions; a++) {
            Action action = problem.getActions().get(a);
            Condition pre = action.getPrecondition();
            Effect eff = action.getUnconditionalEffect();

            List<Integer> prePos = Helpers.getFluentIndices(pre.getPositiveFluents());
            List<Integer> preNeg = Helpers.getFluentIndices(pre.getNegativeFluents());
            List<Integer> effPos = Helpers.getFluentIndices(eff.getPositiveFluents());
            List<Integer> effNeg = Helpers.getFluentIndices(realNegativeEffects(eff));

            for (int t = 0; t < sizePlan; t++) {
                int act = actionVar(a, t);
                for (int f : prePos) {
                    addClause(clauses, -act, fluentVar(f, t));
                }
                for (int f : preNeg) {
                    addClause(clauses, -act, -fluentVar(f, t));
                }
                for (int f : effPos) {
                    addClause(clauses, -act, fluentVar(f, t + 1));
                }
                for (int f : effNeg) {
                    addClause(clauses, -act, -fluentVar(f, t + 1));
                }
            }
        }
    }

    /**
     * Encodes the explanatory frame axioms: if a fluent changes its value between
     * two consecutive time steps, an action that can cause this change was
     * executed.
     * <pre>
     *   NOT f_t AND f_{t+1}  -&gt;  OR { a_t | f in eff+(a) }
     *   f_t AND NOT f_{t+1}  -&gt;  OR { a_t | f in eff-(a) }
     * </pre>
     * which gives the clauses (f_t OR NOT f_{t+1} OR a1_t OR a2_t ...) and
     * (NOT f_t OR f_{t+1} OR d1_t OR d2_t ...).
     *
     * @param sizePlan the maximum size of the plan.
     * @param clauses  the formula to which the clauses are added.
     */
    private void encodeFrameAxioms(int sizePlan, Vec<IVecInt> clauses) {
        for (int t = 0; t < sizePlan; t++) {
            for (int f = 0; f < nbFluents; f++) {
                // f becomes true: one of its adders was executed
                List<Integer> add = adders.get(f);
                int[] clause = new int[add.size() + 2];
                clause[0] = fluentVar(f, t);
                clause[1] = -fluentVar(f, t + 1);
                for (int i = 0; i < add.size(); i++) {
                    clause[i + 2] = actionVar(add.get(i), t);
                }
                addClause(clauses, clause);

                // f becomes false: one of its deleters was executed
                List<Integer> del = deleters.get(f);
                clause = new int[del.size() + 2];
                clause[0] = -fluentVar(f, t);
                clause[1] = fluentVar(f, t + 1);
                for (int i = 0; i < del.size(); i++) {
                    clause[i + 2] = actionVar(del.get(i), t);
                }
                addClause(clauses, clause);
            }
        }
    }

    /**
     * Encodes the mutual exclusion of the actions: at most one action is executed
     * at each time step (complete exclusion axioms). For each step and each pair of
     * actions (a, b) we add the clause (NOT a_t OR NOT b_t).
     *
     * @param sizePlan the maximum size of the plan.
     * @param clauses  the formula to which the clauses are added.
     */
    private void encodeActionMutex(int sizePlan, Vec<IVecInt> clauses) {
        for (int t = 0; t < sizePlan; t++) {
            for (int a = 0; a < nbActions; a++) {
                for (int b = a + 1; b < nbActions; b++) {
                    addClause(clauses, -actionVar(a, t), -actionVar(b, t));
                }
            }
        }
    }

    /**
     * Encodes the problem into a CNF formula that is satisfiable if and only if
     * there is a plan of at most sizePlan steps.
     *
     * @param sizePlan the maximum size of the plan.
     * @return the clauses of the formula.
     */
    public Vec<IVecInt> encode(int sizePlan) {
        this.currentSizePlan = sizePlan;
        Vec<IVecInt> clauses = new Vec<>();
        encodeInitialState(clauses);
        encodeGoal(sizePlan, clauses);
        encodeActions(sizePlan, clauses);
        encodeFrameAxioms(sizePlan, clauses);
        encodeActionMutex(sizePlan, clauses);
        return clauses;
    }

    // ==================================================================================
    // DECODING
    // ==================================================================================

    /**
     * Builds the plan from a model of the formula: for each step t (in increasing
     * order), the action whose variable is true at t (if any) is appended to the
     * plan. Steps without any action are simply skipped.
     *
     * @param model    the model returned by the SAT solver.
     * @param sizePlan the maximum size of the plan.
     * @return the plan.
     */
    public Plan decode(int[] model, int sizePlan) {
        this.currentSizePlan = sizePlan;
        Plan plan = new SequentialPlan();

        // The model contains v or -v for each variable v: we store the true ones
        boolean[] isTrue = new boolean[getNumberOfVariables(sizePlan) + 1];
        for (int literal : model) {
            if (literal > 0 && literal < isTrue.length) {
                isTrue[literal] = true;
            }
        }

        for (int t = 0; t < sizePlan; t++) {
            for (int a = 0; a < nbActions; a++) {
                if (isTrue[actionVar(a, t)]) {
                    plan.add(plan.size(), problem.getActions().get(a));
                }
            }
        }
        return plan;
    }
}
