import networkx as nx
from typing import List, Tuple, Set
from src.core.models import RiskFlag, InvestigationGraph, EntityType

class RiskScoringAgent:
    """Analyzes graph topology and entity attributes to detect financial crime risk patterns."""

    SECRECY_JURISDICTIONS = {"VG", "PA", "KY", "SC", "BZ", "MH", "VU"}

    def evaluate_graph(self, inv_graph: InvestigationGraph) -> Tuple[float, List[RiskFlag]]:
        """
        Evaluates the investigation graph for topological and behavioral risk flags.
        Returns: (composite_risk_score, list_of_risk_flags)
        """
        flags: Set[RiskFlag] = set()
        base_score = 0.0

        # Construct NetworkX DiGraph from investigation graph
        g = nx.DiGraph()
        entities = {node.id: node for node in inv_graph.nodes}
        for node in inv_graph.nodes:
            g.add_node(node.id)

        for edge in inv_graph.edges:
            g.add_edge(edge.from_entity_id, edge.to_entity_id)

        # 1. Check for circular ownership / layering loops
        try:
            cycles = list(nx.simple_cycles(g))
            if cycles:
                flags.add(RiskFlag.CIRCULAR_OWNERSHIP)
                base_score += 0.40
        except Exception:
            pass

        # 2. Check for nominee factories (high degree or explicit nominee metadata)
        for node in inv_graph.nodes:
            # Check explicit metadata
            director_count = node.metadata.get("corporate_director_count", 0)
            if director_count > 50:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                base_score += 0.30

            # Check network degree centrality (in-degree + out-degree in subgraph)
            if g.has_node(node.id) and g.degree(node.id) > 6:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                base_score += 0.25

        # 3. Check for secrecy jurisdictions
        for node in inv_graph.nodes:
            if node.jurisdiction and node.jurisdiction.upper() in self.SECRECY_JURISDICTIONS:
                flags.add(RiskFlag.HIGH_RISK_JURISDICTION)
                base_score += 0.20
                break

        # 4. Check for mass-registered P.O. Box addresses
        addresses = [node.address.lower() for node in inv_graph.nodes if node.address]
        for addr in addresses:
            if "po box" in addr or "p.o. box" in addr:
                flags.add(RiskFlag.MASS_REGISTERED_ADDRESS)
                base_score += 0.15
                break

        # Normalize risk score to [0.0, 1.0]
        final_risk_score = round(min(base_score, 1.0), 2)
        return final_risk_score, sorted(list(flags))
